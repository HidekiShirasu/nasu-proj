# NASU Setup Guide

## Requirements

- Python 3.10 or later. NASU has no required third-party Python runtime dependencies.
- ngspice or LTspice is required to run simulations, but not to generate netlists.
- Wine is required to use the Windows version of LTspice on Linux.

The repository is named `nasu-proj`. Its Python distribution name is also `nasu-proj`, while the import package is named `nasu` (for example, `import nasu.core`).

Unless otherwise noted, run the following commands from the repository root, where `pyproject.toml` is located.

## Installation

Obtain the repository, navigate to its root, and create a virtual environment.

Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

If `py -3` selects a Python version older than 3.10, specify a Python version of 3.10 or later. If you cannot activate the virtual environment in PowerShell, you can invoke its Python executable directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -c "import nasu.core; print('NASU import OK')"
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

`-e` installs in editable mode. For a standard installation without modifying the source, use `python -m pip install .`.

After installation, verify the imports:

```bash
python -c "import nasu.core, nasu.ngspice, nasu.ltspice; print('NASU import OK')"
```

### Optional Dependencies

Install the optional packages for waveform visualization or documentation builds as needed:

```bash
python -m pip install -e ".[plot]"
python -m pip install -e ".[docs]"
```

## Simulator Detection

Install ngspice or LTspice separately, then check whether NASU can detect it:

```bash
python -m nasu.doctor
```

- `AVAILABLE`: The executable was found.
- `NOT_FOUND`: The executable was not found.
- `MISCONFIGURED`: An explicit configuration is invalid.

By default, the exit code is `0` if at least one simulator is available, `1` if neither is found, and `2` if a configuration is invalid. To check a specific simulator, use `--require ngspice` or `--require ltspice`. Use `--require all` to require both.

### Specify an Executable

If automatic detection fails, specify the executable using an environment variable. The following paths are examples; adjust them to your installation.

Windows PowerShell:

```powershell
$env:NASU_NGSPICE_CMD = 'C:\Spice64\bin\ngspice_con.exe'
$env:NASU_LTSPICE_CMD = '"C:\Program Files\ADI\LTspice\LTspice.exe"'
python -m nasu.doctor
```

If a path contains spaces, enclose it in double quotes within the environment variable value, as shown above.

macOS / Linux:

```bash
export NASU_NGSPICE_CMD="/opt/custom/bin/ngspice"
python -m nasu.doctor
```

These settings apply to the current shell. NASU selects a command in the following order:

1. The analysis method's `executable` argument
2. `NASU_NGSPICE_CMD` / `NASU_LTSPICE_CMD`
3. PATH and operating-system-specific default candidates

The legacy `NGSPICE_COMMAND` / `LTSPICE_COMMAND` variables are ignored; migrate
their settings to the corresponding `NASU_*_CMD` variables.

An invalid explicit argument or environment variable produces an error instead of falling back to another candidate. Command strings can include additional arguments, but shell syntax such as pipes and Windows `.bat` / `.cmd` files are not supported.

## Verify Netlist Generation

Save the following example as `example.py` and run it with `python example.py`. It displays the generated netlist without launching a simulator.

```python
from nasu.core import Node
from nasu.ngspice import Ngspice, R, VSRC


class VoltageDivider(Ngspice):
    def circuit(self):
        source = VSRC(self, "DC 3", "VIN")
        upper = R(self, "1k", "R1")
        lower = R(self, "2k", "R2")
        Node(self, (source.p, upper.p), "IN")
        Node(self, (upper.m, lower.p), "OUT")
        Node(self, (source.m, lower.m), "0")


circuit = VoltageDivider()
print("\n".join(circuit.create_netlist()))
```

To run an analysis, for example, use `circuit.tran("1u", "1m")`. Specify `dry_run=True` to generate an analysis deck without launching the simulator. Invalid simulator settings, such as an incorrect environment variable, must still be corrected for a dry run.

## Troubleshooting

- **`No module named nasu`**: Activate the virtual environment used for installation and run the code with the same Python interpreter.
- **`NOT_FOUND`**: Check that the simulator is installed and that PATH or the environment variable is configured correctly. A simulator is not needed for netlist generation alone.
- **`MISCONFIGURED` / `SimulatorConfigError`**: Check the executable path, quoting, execution permissions, and any outdated environment variables.

