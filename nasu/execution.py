"""execution.py: Execution lifecycle and per-Top artifact registry."""

from dataclasses import replace
from pathlib import Path
import warnings

from .artifact_output import ArtifactEntry, ArtifactOrganizeError, _organize_entries
from .spice_runner import (
    ExecutionContext, SimulatorConfigError,
    SimulatorNonZeroExitError, SpiceExecutionError, env_bool, expand_tokens,
    make_context, run_process,
)


def _validate_context(top, context):
    """Resolve and validate a context belonging to a circuit.

    :param top: Circuit that owns the context.
    :param context: Explicit context, or None for the most recent one.
    :return: Validated execution context.
    :raises RuntimeError: If no context is available.
    :raises ValueError: If the context does not belong to the circuit.
    """
    if context is None:
        context = top.last_context
        if context is None:
            raise RuntimeError("No execution context is available")
    if not isinstance(context, ExecutionContext) or top._execution_contexts.get(context.run_id) is not context:
        raise ValueError("Execution context does not belong to this Top")
    return context


def _register(top, context, path, category, origin, verified):
    """Register an artifact within the permitted directories.

    :param top: Circuit owning the artifact registry.
    :param context: Execution context associated with the artifact.
    :param path: Artifact path.
    :param category: Artifact category, ``build`` or ``output``.
    :param origin: Source of the artifact registration.
    :param verified: Whether ownership was verified by NASU.
    :return: Resolved artifact path.
    :raises ValueError: If the category, path, or existing registration is invalid.
    """
    path = Path(path).resolve()
    if category not in ("build", "output"):
        raise ValueError("Artifact category must be build or output")
    if not (path.is_relative_to(context.work_dir) or path.is_relative_to(context.base_dir)):
        raise ValueError("Artifact is outside the permitted directories")
    registry = top._artifact_registry[context.run_id]
    existing = registry.get(path)
    if existing is not None:
        if existing.category != category:
            raise ValueError("Artifact already registered in another category")
        return path
    registry[path] = ArtifactEntry(path, category, origin, verified)
    return path


def register_artifact(top, path, category, context=None):
    """Register a user-provided artifact for an execution.

    :param top: Circuit owning the artifact registry.
    :param path: Artifact path, relative to the work directory if not absolute.
    :param category: Artifact category, ``build`` or ``output``.
    :param context: Execution context, or None for the most recent run.
    :return: Resolved artifact path.
    """
    context = _validate_context(top, context)
    path = Path(path).expanduser()
    return _register(top, context, context.work_dir / path, category, "user_registered", False)


def organize_artifacts(top, *, build_dir="build", output_dir="output", overwrite=False, context=None):
    """Organize verified artifacts associated with an execution.

    :param top: Circuit owning the artifact registry.
    :param build_dir: Build destination, relative to the base directory if needed.
    :param output_dir: Output destination, relative to the base directory if needed.
    :param overwrite: Whether existing destination files may be replaced.
    :param context: Execution context, or None for the most recent run.
    :return: Organization result describing moved and skipped artifacts.
    :raises ArtifactOrganizeError: If an artifact cannot be organized.
    """
    context = _validate_context(top, context)
    build = (context.base_dir / Path(build_dir).expanduser()).resolve()
    output = (context.base_dir / Path(output_dir).expanduser()).resolve()
    registry = top._artifact_registry[context.run_id]
    entries = []
    skipped = []
    for entry in registry.values():
        path = entry.path
        verified = False
        if entry.status == "moved":
            reason = "artifact already moved"
            verified = None
        elif not context.isolated:
            reason = "ownership cannot be established in a shared directory"
            verified = None
        elif not path.is_relative_to(context.work_dir):
            reason = "artifact is outside the isolated work directory"
        elif not path.is_file() or path.is_symlink():
            reason = "artifact is missing or is not a regular file"
        elif not entry.pre_verified_by_nasu and path not in top._created_artifacts[context.run_id]:
            reason = "artifact generation and ownership could not be established"
        else:
            entries.append(replace(entry, verified_at_organize=True))
            continue
        skipped.append(replace(entry, verified_at_organize=verified, status="skipped", reason=reason))
    for path in top._planned_artifacts[context.run_id] - registry.keys():
        skipped.append(ArtifactEntry(path, "output", "simulator_known", status="skipped",
                                     reason="expected output was not confirmed"))
    try:
        result = _organize_entries(entries, build, output, overwrite, skipped)
    except ArtifactOrganizeError as exc:
        _update_registry(top, context, exc.result)
        raise
    _update_registry(top, context, result)
    return result


def _update_registry(top, context, result):
    """Record moved artifacts and invalidate moved measurement RAW files.

    :param top: Circuit owning the artifact registry.
    :param context: Execution context for the affected artifacts.
    :param result: Organization result containing moved entries.
    :return: None.
    """
    registry = top._artifact_registry[context.run_id]
    for entry in result.moved:
        registry[entry.path] = entry
        for data in top._result_data.get(context.run_id, ()):
            if entry.path == (context.work_dir / f"{data.name}.raw").resolve():
                data._raw_moved = True


def _prepare(top, simulator, executable, base_dir, work_dir, dry_run):
    """Create an execution context and initialize its circuit registries.

    :param top: Circuit that will own the context.
    :param simulator: Simulator identifier.
    :param executable: Explicit simulator command, if provided.
    :param base_dir: Base directory for relative paths.
    :param work_dir: Execution directory, or None to use the base directory.
    :param dry_run: Whether simulator execution is disabled.
    :return: Newly created execution context.
    """
    context = make_context(simulator, executable, base_dir, work_dir, dry_run)
    top._execution_contexts[context.run_id] = context
    top._artifact_registry[context.run_id] = {}
    top._planned_artifacts[context.run_id] = set()
    top._created_artifacts[context.run_id] = set()
    top._result_data[context.run_id] = []
    return context


def _files(work_dir):
    """Find regular, non-symlink files under a work directory.

    :param work_dir: Directory to inspect recursively.
    :return: Set of resolved file paths.
    """
    return {path.resolve() for path in work_dir.rglob("*")
            if path.is_file() and not path.is_symlink()}


def _execute(top, context, deck, *, raw=None, log=None, timeout=None,
             batch=True, check=True, organize=False, build_dir="build",
             output_dir="output", overwrite=False, warn_nonzero=False):
    """Run a prepared deck, register outputs, and optionally organize artifacts.

    :param top: Circuit that owns the execution and artifact registry.
    :param context: Prepared execution context.
    :param deck: Path of the deck to execute.
    :param raw: Expected RAW output path, if applicable.
    :param log: Expected log output path, if applicable.
    :param timeout: Maximum run time in seconds, or None.
    :param batch: Whether to run the simulator in batch mode.
    :param check: Whether a nonzero exit raises an exception.
    :param organize: Whether to organize verified artifacts after execution.
    :param build_dir: Build artifact destination.
    :param output_dir: Output artifact destination.
    :param overwrite: Whether organization may replace existing files.
    :param warn_nonzero: Whether to warn on a nonzero exit when check is false.
    :return: Simulation result, including organization information when available.
    :raises SpiceExecutionError: If execution fails or a checked process exits nonzero.
    """
    before = _files(context.work_dir) if context.isolated else set()
    failure = None
    try:
        result = run_process(context, deck, raw=raw, log=log, timeout=timeout, batch=batch)
    except SpiceExecutionError as exc:
        failure = exc
        result = exc.result
    if result is None:
        raise RuntimeError("Execution failed without a result")
    top.last_context, top.last_result = context, result
    if context.isolated and result.executed:
        top._created_artifacts[context.run_id].update(_files(context.work_dir) - before)
    for path in (raw, log):
        if path is not None and path in top._created_artifacts[context.run_id]:
            _register(top, context, path, "output", "simulator_known", True)
    if failure is None and result.returncode not in (None, 0) and check:
        failure = SimulatorNonZeroExitError(
            f"Simulator exited with code {result.returncode}", result
        )
    skipped_reason = None
    if organize and not context.dry_run:
        uses_wine = context.command_prefix and Path(context.command_prefix[0]).name.lower() in ("wine", "wine64")
        if result.timed_out or (result.executed and result.returncode is None):
            skipped_reason = "process termination and descendant writes are not confirmed"
        elif not batch or uses_wine:
            skipped_reason = "process descendants may still be writing"
    if skipped_reason:
        result = replace(result, organize_skipped_reason=skipped_reason)
    elif organize:
        try:
            organized = organize_artifacts(top, build_dir=build_dir, output_dir=output_dir,
                                           overwrite=overwrite, context=context)
        except ArtifactOrganizeError as exc:
            result = replace(result, organize_result=exc.result)
            exc.simulation_result = result
            top.last_context, top.last_result = context, result
            if failure is not None:
                failure.result = result
                failure.organize_error = exc
                raise failure
            raise
        result = replace(result, organize_result=organized)
    top.last_context, top.last_result = context, result
    if failure is not None:
        failure.result = result
        raise failure
    if skipped_reason:
        warnings.warn(f"Automatic artifact organization skipped: {skipped_reason}", RuntimeWarning, stacklevel=3)
    if result.returncode not in (None, 0) and not check and warn_nonzero:
        warnings.warn(f"Simulator exited with code {result.returncode}", RuntimeWarning, stacklevel=3)
    return result


def run_generated(top, simulator, lines, deck_name, raw_name, *, executable=None,
                  base_dir=None, work_dir=None, dry_run=False, strict=None, timeout=None):
    """Write and execute a generated analysis deck.

    :param top: Circuit owning the execution.
    :param simulator: Simulator identifier.
    :param lines: Netlist lines to write.
    :param deck_name: Generated deck filename within the work directory.
    :param raw_name: Expected RAW filename within the work directory.
    :param executable: Optional explicit simulator command.
    :param base_dir: Base directory for relative paths.
    :param work_dir: Execution directory, or None to use the base directory.
    :param dry_run: Whether to write the deck without launching the simulator.
    :param strict: Whether a nonzero exit raises; None uses the environment setting.
    :param timeout: Maximum run time in seconds, or None.
    :return: Simulation result.
    """
    strict_value = strict if strict is not None else bool(env_bool("NASU_STRICT"))
    context = _prepare(top, simulator, executable, base_dir, work_dir, dry_run)
    deck = (context.work_dir / deck_name).resolve()
    raw = (context.work_dir / raw_name).resolve()
    if not deck.is_relative_to(context.work_dir) or not raw.is_relative_to(context.work_dir):
        raise ValueError("Analysis output must be inside the work directory")
    content = expand_tokens("".join(f"{line}\n" for line in lines), context)
    deck.write_text(content, encoding="utf-8" if simulator == "ltspice" else None)
    _register(top, context, deck, "build", "nasu_written", True)
    log = deck.with_suffix(".log")
    top._planned_artifacts[context.run_id].update((raw, log))
    return _execute(top, context, deck, raw=raw, log=log, timeout=timeout,
                    check=strict_value, warn_nonzero=True)


def run_simulation(top, deck_path, *, executable=None, batch=True, timeout=None,
                   dry_run=False, organize=False, build_dir="build", output_dir="output",
                   overwrite=False, check=True, base_dir=None, work_dir=None):
    """Copy and execute an existing simulator deck.

    :param top: Circuit owning the execution and simulator selection.
    :param deck_path: Input deck path, relative to the base directory if needed.
    :param executable: Optional explicit simulator command.
    :param batch: Whether to run the simulator in batch mode.
    :param timeout: Maximum run time in seconds, or None.
    :param dry_run: Whether to prepare the deck without launching the simulator.
    :param organize: Whether to organize verified artifacts after execution.
    :param build_dir: Build artifact destination.
    :param output_dir: Output artifact destination.
    :param overwrite: Whether organization may replace existing files.
    :param check: Whether a nonzero exit raises an exception.
    :param base_dir: Base directory for relative paths.
    :param work_dir: Execution directory, or None to use the base directory.
    :return: Simulation result.
    """
    base = Path.cwd().resolve() if base_dir is None else Path(base_dir).expanduser().resolve()
    source = (base / Path(deck_path).expanduser()).resolve()
    data = source.read_bytes()
    context = _prepare(top, top._simulator_kind, executable, base_dir, work_dir, dry_run)
    deck = context.work_dir / f"{source.stem}__nasu_{context.run_id}{source.suffix}"
    bom = data.startswith(b"\xef\xbb\xbf")
    probe = data[3:] if bom else data
    has_token = any(b"${NASU_" in line for line in probe.splitlines()
                    if not line.lstrip().startswith(b"*"))
    if has_token:
        text = data.decode("utf-8-sig" if bom else "utf-8")
        data = expand_tokens(text, context).encode("utf-8-sig" if bom else "utf-8")
    elif data.startswith((b"\xff\xfe", b"\xfe\xff")) or b"$\x00{\x00N\x00A\x00S\x00U\x00_" in data or b"\x00$\x00{\x00N\x00A\x00S\x00U\x00_" in data:
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = data.decode("utf-16")
        else:
            encoding = "utf-16-le" if b"$\x00{\x00N\x00A\x00S\x00U\x00_" in data else "utf-16-be"
            text = data.decode(encoding)
        if any("${NASU_" in line for line in text.splitlines() if not line.lstrip().startswith("*")):
            raise SimulatorConfigError("Token expansion requires UTF-8 input")
    with deck.open("xb") as target:
        target.write(data)
    _register(top, context, deck, "build", "nasu_written", True)
    log = context.work_dir / f"{deck.stem}.log"
    if batch or context.simulator == "ltspice":
        top._planned_artifacts[context.run_id].add(log)
    return _execute(top, context, deck, log=log, timeout=timeout, batch=batch,
                    check=check, organize=organize, build_dir=build_dir,
                    output_dir=output_dir, overwrite=overwrite)
