"""spice_runner.py: Simulator resolution, execution, and immutable execution results."""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import time
from typing import Literal, Sequence
from uuid import uuid4

from .artifact_output import OrganizeResult

Simulator = Literal["ngspice", "ltspice"]


class SimulatorConfigError(ValueError):
    """Report an invalid simulator command or configuration."""
    pass


class SimulatorNotFoundError(FileNotFoundError):
    """Report that a simulator executable could not be found."""
    pass


class DryRunError(RuntimeError):
    """Report an operation that requires a real simulation after a dry run."""
    pass


class ArtifactMovedError(RuntimeError):
    """Report an operation requiring an artifact that has been moved."""
    pass


class SpiceExecutionError(RuntimeError):
    """Report a simulator execution failure.

    :ivar result: Simulation result associated with the failure, if available.
    :ivar organize_error: Associated artifact organization error, if any.
    """

    def __init__(self, message: str, result: "SimulationResult | None" = None):
        """Create an execution error.

        :param message: Description of the failure.
        :param result: Associated simulation result, if available.
        :return: None.
        """
        super().__init__(message)
        self.result = result
        self.organize_error = None


class SimulatorNonZeroExitError(SpiceExecutionError):
    """Report a checked simulator process that returned a nonzero exit code."""
    pass


class SimulatorLaunchError(SpiceExecutionError):
    """Report a failure to start the simulator process."""
    pass


class SimulatorTimeoutError(SpiceExecutionError):
    """Report a simulator process that exceeded its timeout."""
    pass


@dataclass(frozen=True)
class ExecutionContext:
    """Describe the immutable configuration of one simulation run.

    :ivar run_id: Unique run identifier.
    :ivar simulator: Simulator selected for the run.
    :ivar base_dir: Base directory for resolving paths.
    :ivar work_dir: Directory used for execution.
    :ivar isolated: Whether the work directory differs from the base directory.
    :ivar dry_run: Whether simulator execution is disabled.
    :ivar command_prefix: Resolved executable and configured arguments, if found.
    :ivar command_source: Source of the resolved command, if found.
    """
    run_id: str
    simulator: Simulator
    base_dir: Path
    work_dir: Path
    isolated: bool
    dry_run: bool
    command_prefix: tuple[str, ...] | None
    command_source: Literal["explicit", "env", "auto_detect"] | None


@dataclass(frozen=True)
class SimulationResult:
    """Capture a simulation process and its associated artifacts.

    :ivar context: Execution context.
    :ivar deck_path: Executed or prepared deck path.
    :ivar work_dir: Simulator working directory.
    :ivar argv: Resolved process arguments, if available.
    :ivar executed: Whether a process was started.
    :ivar returncode: Process return code, if available.
    :ivar timed_out: Whether the process exceeded its timeout.
    :ivar stdout: Captured standard output, if available.
    :ivar stderr: Captured standard error, if available.
    :ivar log_path: Verified log path, if available.
    :ivar raw_path: Verified RAW path, if available.
    :ivar duration_sec: Elapsed execution time in seconds.
    :ivar dry_run: Whether the result represents a dry run.
    :ivar organize_result: Artifact organization result, if requested.
    :ivar organize_skipped_reason: Reason automatic organization was skipped.
    """
    context: ExecutionContext
    deck_path: Path
    work_dir: Path
    argv: tuple[str, ...] | None
    executed: bool
    returncode: int | None
    timed_out: bool
    stdout: str | None
    stderr: str | None
    log_path: Path | None
    raw_path: Path | None
    duration_sec: float
    dry_run: bool
    organize_result: OrganizeResult | None = None
    organize_skipped_reason: str | None = None


def env_bool(name: str) -> bool | None:
    """Parse an optional Boolean environment variable.

    :param name: Environment variable name.
    :return: Boolean value, or None when unset or empty.
    :raises SimulatorConfigError: If the value is not a recognized Boolean.
    """
    value = os.environ.get(name, "").strip().lower()
    if not value:
        return None
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    raise SimulatorConfigError(f"Invalid boolean value for {name}")


def _windows_split(value: str) -> list[str]:
    """Split a Windows command string without permitting unquoted shell syntax.

    :param value: Command string to parse.
    :return: Parsed command arguments.
    :raises SimulatorConfigError: If quoting or shell syntax is invalid.
    """
    args: list[str] = []
    i = 0
    while i < len(value):
        while i < len(value) and value[i] in " \t":
            i += 1
        if i == len(value):
            break
        part: list[str] = []
        quoted = False
        while i < len(value) and (quoted or value[i] not in " \t"):
            if value[i] == "\\":
                start = i
                while i < len(value) and value[i] == "\\":
                    i += 1
                count = i - start
                if i < len(value) and value[i] == '"':
                    part.append("\\" * (count // 2))
                    if count % 2:
                        part.append('"')
                    else:
                        quoted = not quoted
                    i += 1
                else:
                    part.append("\\" * count)
            elif value[i] == '"':
                quoted = not quoted
                i += 1
            else:
                if not quoted and value[i] in "|<>&^%":
                    raise SimulatorConfigError("Unsupported shell syntax in command")
                part.append(value[i])
                i += 1
        if quoted:
            raise SimulatorConfigError("Unclosed quotation in command")
        args.append("".join(part))
    return args


def _split_command(value: str) -> list[str]:
    """Parse a simulator command using platform-specific quoting rules.

    :param value: Command string to parse.
    :return: Parsed command arguments.
    :raises SimulatorConfigError: If quoting or shell syntax is invalid.
    """
    if os.name == "nt":
        return _windows_split(value)
    quote = None
    escaped = False
    for char in value:
        if escaped:
            escaped = False
        elif char == "\\" and quote != "'":
            escaped = True
        elif quote:
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char in "|<>;&`$":
            raise SimulatorConfigError("Unsupported shell syntax in command")
    if quote or escaped:
        raise SimulatorConfigError("Invalid quoting in command")
    try:
        return shlex.split(value, posix=True)
    except ValueError as exc:
        raise SimulatorConfigError("Invalid quoting in command") from exc


def _executable(path: Path) -> bool:
    """Check whether a path names an allowed executable file.

    :param path: Candidate executable path.
    :return: True if the path is usable as an executable.
    """
    if os.name == "nt" and path.suffix.lower() in (".bat", ".cmd"):
        return False
    return path.is_file() and (os.name == "nt" or os.access(path, os.X_OK))


def _resolve_path(value: str, base_dir: Path, *, executable: bool = True) -> Path | None:
    """Resolve a file path or command name relative to a base directory or PATH.

    :param value: File path or command name.
    :param base_dir: Base for relative paths and PATH entries.
    :param executable: Require an executable rather than a readable file.
    :return: Resolved path, or None if no suitable file is found.
    """
    path = Path(value).expanduser()
    if path.is_absolute():
        candidates = [path]
    elif path.parent != Path(".") or "/" in value or (os.name == "nt" and "\\" in value) or path.drive:
        if os.name == "nt" and path.drive and not path.root and path.drive.lower() != base_dir.drive.lower():
            raise SimulatorConfigError("Drive-relative command is on a different drive")
        if os.name == "nt" and path.root and not path.drive:
            candidates = [Path(base_dir.anchor) / str(path).lstrip("\\/")]
        elif os.name == "nt" and path.drive and not path.root:
            candidates = [base_dir / str(path)[len(path.drive):]]
        else:
            candidates = [base_dir / path]
    else:
        parts = os.environ.get("PATH", "").split(os.pathsep)
        directories = [base_dir / p for p in parts if p or os.name != "nt"]
        names = [value]
        if os.name == "nt" and not path.suffix:
            names += [value + ext.lower() for ext in os.environ.get("PATHEXT", ".COM;.EXE").split(";")]
        candidates = [directory / name for directory in directories for name in names]
    for candidate in candidates:
        candidate = candidate.resolve()
        if _executable(candidate) if executable else candidate.is_file() and os.access(candidate, os.R_OK):
            return candidate
    return None


def _auto_candidates(simulator: Simulator) -> list[str]:
    """List platform-specific executable candidates for a simulator.

    :param simulator: Simulator identifier.
    :return: Ordered command names and paths to probe.
    """
    if simulator == "ngspice":
        if os.name == "nt":
            return ["ngspice_con.exe",
                    r"C:\Spice64\bin\ngspice_con.exe",
                    r"C:\Program Files\ngspice\bin\ngspice_con.exe",
                    "ngspice",
                    "ngspice.exe",
                    ]
        return ["ngspice",
                "/opt/homebrew/bin/ngspice",
                "/usr/local/bin/ngspice",
                "/usr/bin/ngspice"]
    if os.name == "nt":
        candidates = ["ltspice", "LTspice.exe", "XVIIx64.exe"]
        for key, suffix in (("LOCALAPPDATA", r"Programs\ADI\LTspice\LTspice.exe"),
                            ("ProgramFiles", r"ADI\LTspice\LTspice.exe"),
                            ("ProgramFiles", r"LTC\LTspiceXVII\XVIIx64.exe")):
            if os.environ.get(key):
                candidates.append(str(Path(os.environ[key]) / suffix))
        return candidates
    if sys.platform == "darwin":
        return ["ltspice", "/Applications/LTspice.app/Contents/MacOS/LTspice"]
    return ["ltspice", str(Path.home() / ".wine/drive_c/Program Files/ADI/LTspice/LTspice.exe")]


def resolve_simulator(
    simulator: Simulator,
    executable: str | Path | Sequence[str] | None,
    base_dir: Path,
) -> tuple[tuple[str, ...] | None, Literal["explicit", "env", "auto_detect"] | None]:
    """Resolve an explicit, environment-configured, or auto-detected simulator.

    :param simulator: Simulator identifier.
    :param executable: Explicit executable or command sequence, if supplied.
    :param base_dir: Base directory for resolving relative paths.
    :return: Command prefix and source, or ``(None, None)`` when not found.
    :raises SimulatorConfigError: If an explicitly configured command is invalid.
    """
    source: Literal["explicit", "env", "auto_detect"] = "explicit"
    if executable is not None:
        args = [str(executable)] if isinstance(executable, (str, Path)) else list(executable)
    else:
        source = "env"
        value = os.environ.get(f"NASU_{simulator.upper()}_CMD", "")
        if not value.strip():
            value = ""
        args = _split_command(value) if value else []
        if not value:
            source = "auto_detect"
            for candidate in _auto_candidates(simulator):
                try:
                    resolved = _resolve_command([candidate], base_dir)
                except SimulatorConfigError:
                    continue
                if resolved is not None:
                    return resolved, source
            return None, None
    if not args or not isinstance(args[0], str) or not args[0]:
        raise SimulatorConfigError("Empty simulator command")
    if any(not isinstance(arg, str) for arg in args):
        raise SimulatorConfigError("Command arguments must be strings")
    if any("\0" in arg for arg in args):
        raise SimulatorConfigError("Command arguments cannot contain NUL")
    resolved = _resolve_command(args, base_dir)
    if resolved is None:
        raise SimulatorConfigError("Configured simulator executable is not available")
    # Validate mode-independent conflicts during diagnostics as well as execution.
    prefix_size = 2 if sys.platform.startswith("linux") and Path(resolved[0]).name.lower() in ("wine", "wine64") else 1
    requested_interactive = simulator == "ngspice" and any(
        arg.lower() in ("-i", "--interactive") for arg in resolved[prefix_size:]
    )
    validation_context = ExecutionContext("", simulator, base_dir, base_dir, False, False, resolved, source)
    _arguments(validation_context, base_dir / "deck.cir", not requested_interactive, base_dir / "deck.log")
    return resolved, source


def _resolve_command(args: list[str], base_dir: Path) -> tuple[str, ...] | None:
    """Resolve command arguments, including Wine and Windows executables on Linux.

    :param args: Command arguments to resolve.
    :param base_dir: Base directory for relative paths.
    :return: Resolved command prefix, or None if a required executable is absent.
    """
    name = Path(args[0]).name.lower()
    is_wine = sys.platform.startswith("linux") and name in ("wine", "wine64")
    is_exe = sys.platform.startswith("linux") and name.endswith(".exe")
    if is_wine or is_exe:
        if is_wine:
            if len(args) < 2 or not args[1].lower().endswith(".exe"):
                raise SimulatorConfigError("Wine requires an EXE as its first argument")
            wine = _resolve_path(args[0], base_dir)
            exe = _resolve_path(args[1], base_dir, executable=False)
            rest = args[2:]
        else:
            wine = _resolve_path("wine", base_dir)
            exe = _resolve_path(args[0], base_dir, executable=False)
            rest = args[1:]
        if wine is None or exe is None:
            return None
        return (str(wine), str(exe), *rest)
    path = _resolve_path(args[0], base_dir)
    return (str(path), *args[1:]) if path is not None else None


def make_context(
    simulator: Simulator,
    executable: str | Path | Sequence[str] | None,
    base_dir: str | Path | None,
    work_dir: str | Path | None,
    dry_run: bool,
) -> ExecutionContext:
    """Create a run context and, when requested, an isolated work directory.

    :param simulator: Simulator identifier.
    :param executable: Explicit simulator command, if supplied.
    :param base_dir: Base directory, or None for the current directory.
    :param work_dir: Work directory, or None to use the base directory.
    :param dry_run: Whether simulator execution is disabled.
    :return: Immutable execution context.
    :raises SimulatorNotFoundError: If no executable is found for a real run.
    """
    dry = bool(env_bool("NASU_DRY_RUN")) or dry_run
    base = Path.cwd().resolve() if base_dir is None else Path(base_dir).expanduser().resolve()
    if not base.is_dir():
        raise NotADirectoryError(base)
    work = base if work_dir is None else (base / Path(work_dir).expanduser()).resolve()
    prefix, source = resolve_simulator(simulator, executable, base)
    if prefix is None and not dry:
        raise SimulatorNotFoundError(f"{simulator} executable not found")
    isolated = work != base
    if isolated:
        work.mkdir(parents=True, exist_ok=False)
    return ExecutionContext(uuid4().hex, simulator, base, work, isolated, dry, prefix, source)


_TOKEN = re.compile(r"\$\$?\{NASU_[^}]*\}")


def expand_tokens(text: str, context: ExecutionContext) -> str:
    """Expand NASU directory tokens outside SPICE comment lines.

    :param text: Deck text to expand.
    :param context: Execution context supplying directory paths.
    :return: Text with supported tokens expanded.
    :raises ValueError: If an unknown NASU token is encountered.
    """
    def substitute(match: re.Match[str]) -> str:
        """Expand or unescape one NASU directory token.

        :param match: Regular-expression match containing the token.
        :return: Expanded path or unescaped token.
        :raises ValueError: If the token is not supported.
        """
        token = match.group()
        if token.startswith("$$"):
            if token[1:] in ("${NASU_BASE_DIR}", "${NASU_WORK_DIR}"):
                return token[1:]
            raise ValueError(f"Unknown NASU token: {token}")
        if token == "${NASU_BASE_DIR}":
            return str(context.base_dir)
        if token == "${NASU_WORK_DIR}":
            return str(context.work_dir)
        raise ValueError(f"Unknown NASU token: {token}")
    return "".join(line if line.lstrip().startswith("*") else _TOKEN.sub(substitute, line)
                   for line in text.splitlines(keepends=True))


def _arguments(context: ExecutionContext, deck: Path, batch: bool, log: Path | None) -> tuple[str, ...] | None:
    """Build and validate simulator process arguments for a deck.

    :param context: Execution context and configured command.
    :param deck: Deck path to execute.
    :param batch: Whether to request batch execution.
    :param log: Log path, if applicable.
    :return: Process argument tuple, or None when no command is configured.
    :raises SimulatorConfigError: If configured options conflict with the run.
    """
    if context.command_prefix is None:
        return None
    prefix = list(context.command_prefix)
    start = 2 if sys.platform.startswith("linux") and Path(prefix[0]).name.lower() in ("wine", "wine64") else 1
    user = prefix[start:]
    kept: list[str] = []
    mode = "-b" if batch else "-i"
    value_options = {"-t", "--term", "-d", "--define"}
    i = 0
    while i < len(user):
        arg = user[i]
        lower = arg.lower()
        if context.simulator == "ngspice":
            if lower in ("-b", "--batch", "-i", "--interactive"):
                requested = "-b" if lower in ("-b", "--batch") else "-i"
                if requested != mode:
                    raise SimulatorConfigError("Conflicting ngspice execution mode")
            elif (lower in ("-s", "--server", "-p", "--pipe", "-h", "--help", "-v", "--version")
                  or lower.startswith(("-o", "-r", "-c", "--output", "--rawfile", "--circuit"))):
                raise SimulatorConfigError("Conflicting ngspice option")
            elif lower in value_options:
                if i + 1 >= len(user):
                    raise SimulatorConfigError("Missing simulator option value")
                kept.extend((arg, user[i + 1]))
                i += 1
            elif arg.startswith("-t") and len(arg) > 2:
                kept.append(arg)
            elif (lower.startswith(("--batch=", "--interactive="))
                  or re.fullmatch(r"-[a-zA-Z]{2,}", arg)):
                raise SimulatorConfigError("Ambiguous ngspice option")
            elif not arg.startswith("-"):
                raise SimulatorConfigError("Additional simulator deck is not allowed")
            else:
                kept.append(arg)
        else:
            if lower == "-b":
                if not batch:
                    raise SimulatorConfigError("Conflicting LTspice execution mode")
            elif not arg.startswith("-"):
                raise SimulatorConfigError("Additional simulator deck is not allowed")
            else:
                kept.append(arg)
        i += 1
    args = prefix[:start] + kept
    if context.simulator == "ngspice":
        args.append(mode)
        if batch and log is not None:
            args.extend(["-o", str(log)])
    elif batch:
        args.append("-b")
    args.append(str(deck))
    return tuple(args)


def run_process(
    context: ExecutionContext,
    deck: Path,
    *,
    batch: bool = True,
    timeout: float | None = None,
    raw: Path | None = None,
    log: Path | None = None,
) -> SimulationResult:
    """Run a simulator process or return a dry-run result.

    :param context: Execution context.
    :param deck: Deck path to execute.
    :param batch: Whether to run in batch mode.
    :param timeout: Maximum run time in seconds, or None.
    :param raw: Expected RAW output path, if applicable.
    :param log: Expected log output path, if applicable.
    :return: Process status and verified artifact paths.
    :raises SimulatorLaunchError: If the process cannot be started.
    :raises SimulatorTimeoutError: If the process exceeds its timeout.
    """
    argv = _arguments(context, deck, batch, log)
    if context.dry_run:
        return SimulationResult(context, deck, context.work_dir, argv, False, None, False,
                                None, None, None, None, 0.0, True)
    if argv is None:
        raise SimulatorNotFoundError(f"{context.simulator} executable not found")
    started = time.monotonic()
    raw_before = raw.exists() if raw else False
    log_before = log.exists() if log else False
    try:
        proc = subprocess.Popen(
            argv, cwd=context.work_dir, shell=False,
            stdin=subprocess.DEVNULL if batch else None,
            stdout=subprocess.PIPE if batch else None,
            stderr=subprocess.PIPE if batch else None,
            text=True,
            errors="replace",
            start_new_session=(os.name != "nt"),
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
    except OSError as exc:
        result = SimulationResult(context, deck, context.work_dir, argv, False, None, False,
                                  None, None, None, None, time.monotonic() - started, False)
        raise SimulatorLaunchError("Simulator launch failed", result) from exc
    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as timeout_error:
        timed_out = True
        termination_errors = []
        try:
            if os.name != "nt":
                os.killpg(proc.pid, signal.SIGTERM)
            else:
                proc.terminate()
        except ProcessLookupError:
            pass
        except OSError as exc:
            termination_errors.append(str(exc))
        try:
            stdout, stderr = proc.communicate(timeout=2)
        except subprocess.TimeoutExpired as timeout_error:
            try:
                if os.name != "nt":
                    os.killpg(proc.pid, signal.SIGKILL)
                else:
                    proc.kill()
            except ProcessLookupError:
                pass
            except OSError as exc:
                termination_errors.append(str(exc))
            try:
                stdout, stderr = proc.communicate(timeout=2)
            except subprocess.TimeoutExpired as timeout_error:
                stdout = timeout_error.output
                stderr = timeout_error.stderr
                if isinstance(stdout, bytes):
                    stdout = stdout.decode(errors="replace")
                if isinstance(stderr, bytes):
                    stderr = stderr.decode(errors="replace")
                termination_errors.append("Process termination could not be confirmed")
    if not batch:
        stdout, stderr = None, None
    confirmed_raw = raw if context.isolated and raw and not raw_before and raw.is_file() else None
    confirmed_log = log if context.isolated and log and not log_before and log.is_file() else None
    result = SimulationResult(
        context, deck, context.work_dir, argv, True, proc.returncode, timed_out,
        stdout, stderr, confirmed_log, confirmed_raw if proc.returncode == 0 and not timed_out else None,
        time.monotonic() - started, False,
    )
    if timed_out:
        message = "Simulator timed out"
        if termination_errors:
            message += "; " + "; ".join(termination_errors)
        raise SimulatorTimeoutError(message, result)
    return result
