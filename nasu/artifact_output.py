"""artifact_output.py: Explicit, non-destructive organization of simulation artifacts."""

from dataclasses import dataclass, replace
import os
from pathlib import Path
import shutil
from typing import Iterable, Literal
from uuid import uuid4


@dataclass(frozen=True)
class ArtifactEntry:
    """Describe one artifact and its organization state.

    :ivar path: Original absolute artifact path.
    :ivar category: Destination category, ``build`` or ``output``.
    :ivar origin: How the artifact was registered.
    :ivar pre_verified_by_nasu: Whether NASU verified ownership at registration.
    :ivar verified_at_organize: Ownership verification result, if checked.
    :ivar status: Current organization status.
    :ivar moved_to: Destination path after a successful move, if any.
    :ivar reason: Explanation for a skipped or failed artifact, if any.
    """
    path: Path
    category: Literal["build", "output"]
    origin: Literal["nasu_written", "simulator_known", "user_registered"]
    pre_verified_by_nasu: bool = False
    verified_at_organize: bool | None = None
    status: Literal["pending", "moved", "skipped", "failed"] = "pending"
    moved_to: Path | None = None
    reason: str | None = None


@dataclass(frozen=True)
class ArtifactOrganizeItemError:
    """Record an error encountered while organizing an artifact.

    :ivar path: Source artifact path.
    :ivar dest_path: Intended destination, if known.
    :ivar temp_path: Remaining temporary copy, if any.
    :ivar stage: Operation during which the error occurred.
    :ivar error_type: Exception type name.
    :ivar message: Error message.
    :ivar dest_published: Whether the destination was already published.
    """
    path: Path
    dest_path: Path | None
    temp_path: Path | None
    stage: Literal["validate", "copy", "replace", "publish", "remove_source", "cleanup_temp"]
    error_type: str
    message: str
    dest_published: bool


@dataclass(frozen=True)
class OrganizeResult:
    """Summarize an artifact organization attempt.

    :ivar build_dir: Destination for build artifacts.
    :ivar output_dir: Destination for output artifacts.
    :ivar moved: Successfully moved entries.
    :ivar remaining: Entries whose source files remain.
    :ivar skipped: Entries intentionally skipped.
    :ivar errors: Errors recorded during the attempt.
    """
    build_dir: Path
    output_dir: Path
    moved: tuple[ArtifactEntry, ...] = ()
    remaining: tuple[ArtifactEntry, ...] = ()
    skipped: tuple[ArtifactEntry, ...] = ()
    errors: tuple[ArtifactOrganizeItemError, ...] = ()


class ArtifactOrganizeError(RuntimeError):
    """Report a partially failed artifact organization.

    :ivar result: Organization result including individual errors.
    :ivar simulation_result: Associated simulation result, when available.
    """

    def __init__(self, result: OrganizeResult, simulation_result=None):
        """Create an error with the partial organization result.

        :param result: Result containing failures and completed moves.
        :param simulation_result: Associated simulation result, if any.
        :return: None.
        """
        super().__init__("One or more artifacts could not be organized")
        self.result = result
        self.simulation_result = simulation_result


def _signature(path: Path) -> tuple[int, int, int, int]:
    """Read filesystem attributes used to detect changes during a copy.

    :param path: File to inspect.
    :return: Device, inode, size, and modification time in nanoseconds.
    """
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def _organize_entries(
    entries: Iterable[ArtifactEntry],
    build_dir: Path,
    output_dir: Path,
    overwrite: bool,
    skipped: Iterable[ArtifactEntry] = (),
) -> OrganizeResult:
    """Move registered entries safely, collecting skips and failures.

    :param entries: Artifacts to move.
    :param build_dir: Destination directory for build artifacts.
    :param output_dir: Destination directory for output artifacts.
    :param overwrite: Whether existing destination files may be replaced.
    :param skipped: Entries already excluded from organization.
    :return: Result describing moved, remaining, skipped, and failed entries.
    :raises ArtifactOrganizeError: If any entry cannot be organized.
    """
    moved: list[ArtifactEntry] = []
    skipped_items = list(skipped)
    remaining: list[ArtifactEntry] = [entry for entry in skipped_items if entry.path.is_file()]
    errors: list[ArtifactOrganizeItemError] = []

    for entry in entries:
        src = entry.path
        directory = build_dir if entry.category == "build" else output_dir
        dest = directory / src.name
        if src == dest:
            item = replace(entry, status="skipped", reason="source and destination are identical")
            skipped_items.append(item)
            remaining.append(item)
            continue
        temp = directory / f".{dest.name}.tmp.{os.getpid()}.{uuid4().hex}"
        stage: Literal["validate", "copy", "replace", "publish", "remove_source", "cleanup_temp"] = "validate"
        published = False
        temp_created = False
        try:
            directory.mkdir(parents=True, exist_ok=True)
            before = _signature(src)
            stage = "copy"
            with src.open("rb") as source, temp.open("xb") as target:
                temp_created = True
                shutil.copyfileobj(source, target)
                target.flush()
                os.fsync(target.fileno())
            if temp.stat().st_size != before[2] or _signature(src) != before:
                raise OSError("source changed during copy")
            stage = "replace" if overwrite else "publish"
            if overwrite:
                os.replace(temp, dest)
                temp_created = False
            else:
                os.link(temp, dest)
            published = True
            if temp_created:
                stage = "cleanup_temp"
                temp.unlink()
                temp_created = False
            stage = "remove_source"
            if _signature(src) != before:
                raise OSError("source changed after publication")
            src.unlink()
            moved.append(replace(entry, status="moved", moved_to=dest, reason=None))
        except OSError as exc:
            cleanup_failure = None
            if temp_created and stage != "cleanup_temp":
                try:
                    temp.unlink()
                    temp_created = False
                except OSError as cleanup_error:
                    cleanup_failure = cleanup_error
            errors.append(ArtifactOrganizeItemError(
                src, dest, temp if temp_created else None, stage,
                type(exc).__name__, str(exc), published,
            ))
            if cleanup_failure is not None:
                errors.append(ArtifactOrganizeItemError(
                    src, dest, temp, "cleanup_temp", type(cleanup_failure).__name__,
                    str(cleanup_failure), published,
                ))
            remaining.append(replace(entry, status="failed", reason=str(exc)))

    result = OrganizeResult(build_dir, output_dir, tuple(moved), tuple(remaining),
                            tuple(skipped_items), tuple(errors))
    if errors:
        raise ArtifactOrganizeError(result)
    return result


def organize_artifacts(
    *,
    build_files: Iterable[str | Path] = (),
    output_files: Iterable[str | Path] = (),
    source_dir: str | Path | None = None,
    build_dir: str | Path = "build",
    output_dir: str | Path = "output",
    overwrite: bool = False,
) -> OrganizeResult:
    """Move explicitly selected files; callers are responsible for ownership.

    :param build_files: Build artifact paths to move.
    :param output_files: Output artifact paths to move.
    :param source_dir: Base for relative source paths; defaults to the current directory.
    :param build_dir: Destination directory for build artifacts.
    :param output_dir: Destination directory for output artifacts.
    :param overwrite: Whether existing destination files may be replaced.
    :return: Result describing the organization attempt.
    :raises FileNotFoundError: If a selected source is not a file.
    :raises ArtifactOrganizeError: If an artifact cannot be organized.
    """
    source = Path.cwd() if source_dir is None else Path(source_dir).expanduser().resolve()
    entries: list[ArtifactEntry] = []
    for category, paths in (("build", build_files), ("output", output_files)):
        for value in paths:
            path = Path(value).expanduser()
            path = (source / path).resolve()
            if not path.is_file():
                raise FileNotFoundError(path)
            entries.append(ArtifactEntry(path, category, "user_registered"))
    return _organize_entries(
        entries, Path(build_dir).expanduser().resolve(),
        Path(output_dir).expanduser().resolve(), overwrite,
    )
