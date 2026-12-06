"""doctor.py: Simulator availability diagnostics."""

import argparse
from dataclasses import asdict, dataclass
import json
import platform
from pathlib import Path
from typing import Literal, Sequence

from .spice_runner import SimulatorConfigError, resolve_simulator


@dataclass(frozen=True)
class SimulatorDiagnostic:
    """Describe simulator discovery and configuration.

    :ivar status: Availability or configuration status.
    :ivar simulator: Simulator that was checked.
    :ivar source: Source of the selected command.
    :ivar error_type: Configuration exception type, if applicable.
    :ivar uses_wine: Whether the command runs through Wine.
    :ivar issues: Human-readable diagnostic issues.
    """
    status: Literal["available", "not_found", "misconfigured"]
    simulator: Literal["ngspice", "ltspice"]
    source: Literal["explicit", "env", "auto_detect", "none"]
    error_type: str | None
    uses_wine: bool
    issues: tuple[str, ...]


def diagnose_simulator(
    simulator: Literal["ngspice", "ltspice"], *,
    executable: str | Path | Sequence[str] | None = None,
    base_dir: str | Path | None = None,
) -> SimulatorDiagnostic:
    """Check whether a simulator command is configured and available.

    :param simulator: Simulator to diagnose.
    :param executable: Optional explicit executable or command sequence.
    :param base_dir: Base directory for resolving relative paths.
    :return: Diagnostic status, source, and any issues.
    :raises ValueError: If the simulator name is not supported.
    :raises NotADirectoryError: If the base directory does not exist.
    """
    if simulator not in ("ngspice", "ltspice"):
        raise ValueError("Unknown simulator")
    base = Path.cwd().resolve() if base_dir is None else Path(base_dir).expanduser().resolve()
    if not base.is_dir():
        raise NotADirectoryError(base)
    try:
        prefix, source = resolve_simulator(simulator, executable, base)
    except SimulatorConfigError as exc:
        source = "explicit" if executable is not None else "env"
        return SimulatorDiagnostic("misconfigured", simulator, source,
                                   type(exc).__name__, False, ("Invalid simulator configuration",))
    if prefix is None:
        return SimulatorDiagnostic("not_found", simulator, "none", None, False,
                                   ("Simulator executable was not found",))
    uses_wine = Path(prefix[0]).name.lower() in ("wine", "wine64")
    return SimulatorDiagnostic("available", simulator, source or "none", None, uses_wine, ())


def main(argv: Sequence[str] | None = None) -> int:
    """Print simulator diagnostics for the command-line interface.

    :param argv: Command-line arguments, or None to use process arguments.
    :return: Exit status: zero on success, one if unavailable, two if misconfigured.
    """
    parser = argparse.ArgumentParser(description="Diagnose NASU simulator configuration")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--require", choices=("any", "all", "ltspice", "ngspice"), default="any")
    args = parser.parse_args(argv)
    results = [diagnose_simulator("ngspice"), diagnose_simulator("ltspice")]
    if args.as_json:
        print(json.dumps({"os": platform.system(), "python": platform.python_version(),
                          "simulators": [asdict(item) for item in results]}))
    else:
        print(f"OS: {platform.system()}, Python: {platform.python_version()}")
        for item in results:
            print(f"{item.simulator}: {item.status.upper()} ({item.source})")
            for issue in item.issues:
                print(f"  {issue}")
    if any(item.status == "misconfigured" for item in results):
        return 2
    available = {item.simulator for item in results if item.status == "available"}
    if args.require == "any":
        return 0 if available else 1
    if args.require == "all":
        return 0 if len(available) == 2 else 1
    return 0 if args.require in available else 1


if __name__ == "__main__":
    raise SystemExit(main())
