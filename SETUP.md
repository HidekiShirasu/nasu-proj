# NASU Setup and Installation Guide

This guide explains how to set up the Python-based circuit design and simulation framework **`nasu`** in a new environment and run simulations directly with external SPICE simulators (**ngspice** / **LTspice**).

The GitHub repository is named `nasu-proj`, and the distribution package is also named `nasu-proj`. In Python code, import the package as `nasu` (for example, `import nasu.core`).

---

## 1. Requirements

* **OS:** Windows 10/11, macOS, or Linux
* **Python:** Python 3.10 or later (`nasu` has no required third-party runtime dependencies)
* **External simulator (required to run simulations):**
  * **ngspice** and/or **LTspice**
  * Netlist generation and dry runs (`dry_run=True`) work without an installed simulator.

---

## 2. Installing `nasu`

### 2.1 Clone the repository and create a virtual environment (`venv`)

Clone the repository from GitHub, then create and activate a dedicated Python virtual environment.

```bash
git clone https://github.com/HidekiShirasu/nasu-proj.git
cd nasu-proj
```

**Windows (PowerShell):**
```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
```
> **Note:** If PowerShell restricts script execution, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` beforehand.

**macOS / Linux:**
```bash
python3.10 -m venv .venv
source .venv/bin/activate
```

When the virtual environment is active, `(.venv)` appears at the beginning of the terminal prompt.

### 2.2 Install the package

Install `nasu` while the virtual environment is active.

* **Standard installation (for using it as a library):**
  ```bash
  python -m pip install --upgrade pip
  python -m pip install .
  ```

* **Editable installation (for modifying the source or developing from another folder):**
  ```bash
  python -m pip install --upgrade pip
  python -m pip install -e .
  ```
  > **Working on circuits in another folder:** Create a virtual environment in your circuit-analysis project folder and run `python -m pip install -e /path/to/nasu-proj`. This lets you use the latest `nasu` source as you make changes.

### 2.3 Verify the import

Run the following command and confirm that it exits without an error:

```bash
python -c "import nasu.core, nasu.ngspice, nasu.ltspice; print('nasu import OK')"
```

---

## 3. Automatic simulator detection and diagnostics (`nasu.doctor`)

`nasu` automatically searches standard installation paths for each OS and the `PATH` environment variable. If a simulator is installed in a standard location, it should run **without any path configuration**.

### 3.1 Standard paths searched automatically

| OS | LTspice search candidates | ngspice search candidates |
| :--- | :--- | :--- |
| **Windows** | ・Commands on `PATH`: `ltspice` / `LTspice.exe` / `XVIIx64.exe`<br>・`%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe`<br>・`%ProgramFiles%\ADI\LTspice\LTspice.exe`<br>・`%ProgramFiles%\LTC\LTspiceXVII\XVIIx64.exe` | ・Commands on `PATH`: `ngspice` / `ngspice_con.exe` / `ngspice.exe`<br>・`C:\Spice64\bin\ngspice_con.exe`<br>・`C:\Program Files\ngspice\bin\ngspice_con.exe` |
| **macOS** | ・Commands on `PATH`<br>・`/Applications/LTspice.app/Contents/MacOS/LTspice` | ・Commands on `PATH`<br>・`/opt/homebrew/bin/ngspice`<br>・`/usr/local/bin/ngspice` |
| **Linux** | ・Commands on `PATH`<br>・When Wine is installed: `~/.wine/drive_c/Program Files/ADI/LTspice/LTspice.exe` | ・Commands on `PATH`<br>・`/usr/bin/ngspice`<br>・`/usr/local/bin/ngspice` |

### 3.2 Check detection with the diagnostic command

Run the included diagnostic CLI (`nasu.doctor`) to check whether the simulators are detected.

```bash
python -m nasu.doctor
```

* **`AVAILABLE`:** The simulator is linked. **Skip section 4 and continue to section 5.**
* **`NOT_FOUND`:** The simulator is installed outside the standard paths. Specify its path using the instructions in section 4.
* **`MISCONFIGURED`:** An environment variable or explicit path refers to a missing file or contains a configuration error. Review section 4 and correct the setting.

> **Exit codes for CI / automation:**
> Run `python -m nasu.doctor --require all` (or `any` / `ltspice` / `ngspice`). It returns exit code `0` when the requirement is met, `1` when a simulator is not found, and `2` when the configuration is invalid.

---

## 4. Configure simulator paths for custom installations

If `nasu.doctor` returns `NOT_FOUND` because a simulator was extracted from a ZIP archive or installed in a custom folder, specify its executable using one of the methods below.

### Method A: Set an environment variable (recommended)

`nasu` resolves the executable using this precedence:

1. The method argument `executable=...`
2. The environment variable `NASU_NGSPICE_CMD` / `NASU_LTSPICE_CMD`
3. The OS `PATH`
4. The OS standard installation paths

#### Windows (PowerShell)
Add these lines to the end of `.venv\Scripts\Activate.ps1` to set them automatically whenever the virtual environment is activated.

```powershell
# ngspice (the console version, ngspice_con.exe, is recommended for batch runs)
$env:NASU_NGSPICE_CMD = "C:\ngspice-47_64\Spice64\bin\ngspice_con.exe"

# Set only if the Windows version of ngspice reports an initialization-file error
$env:NGSPICE_PATH = "C:\ngspice-47_64\Spice64\share\ngspice"

# LTspice
$env:NASU_LTSPICE_CMD = '"C:\Program Files\ADI\LTspice\LTspice.exe"'
```

#### macOS / Linux
Add these lines to `.venv/bin/activate` or your shell configuration file (`~/.bashrc` / `~/.zshrc`).

```bash
# ngspice
export NASU_NGSPICE_CMD="/opt/custom/bin/ngspice"

# LTspice (on Linux, Wine is automatically prepended when a .exe is specified)
export NASU_LTSPICE_CMD="/opt/custom/LTspice.exe"
```

After configuring the path, run `python -m nasu.doctor` again and confirm that the simulator is `AVAILABLE`.

### Method B: Specify the path directly in Python code

To specify a binary only for a particular script without changing environment variables, pass the `executable` argument.

```python
res = tb.tran("10u", "5m", executable=r"C:\ngspice-47_64\Spice64\bin\ngspice_con.exe")
```

---

## 5. First run and direct simulation

After completing setup, save the following test script in any working folder and run it.

### 5.1 Sample script (`test_rc_lpf.py`)

```python
from nasu.core import Node
from nasu.ngspice import Ngspice, R, C, VSRC


class RcLowPass(Ngspice):
    def circuit(self):
        # 1. Define components (1 kHz, 1 Vpp sine wave, R=1kΩ, C=100nF)
        vin = VSRC(self, "SIN(0 0.5 1k)", "VIN")
        r1 = R(self, "1k", "R1")
        c1 = C(self, "100n", "C1")

        # 2. Connect nodes
        Node(self, (vin.p, r1.p), "IN")
        Node(self, (r1.m, c1.p), "OUT")
        Node(self, (vin.m, c1.m), "0")


if __name__ == "__main__":
    tb = RcLowPass()
    tb.name = "rc_lpf"

    # 1. Dry run (generate the netlist without starting an external process)
    dry_res = tb.tran("10u", "5m", dry_run=True)
    assert dry_res.is_dry_run
    print("Dry run successful: deck generated")

    # 2. Run the simulation directly
    res = tb.tran("10u", "5m")
    print("Exit code:", tb.last_result.returncode)
    print("Generated RAW path:", tb.last_result.raw_path)
```

### 5.2 Run and verify the results

```bash
python test_rc_lpf.py
```

Setup is complete if the following output appears and `rc_lpf_tran.cir`, `rc_lpf_tran.raw`, and `rc_lpf_tran.log` are generated in the working directory.

```text
Dry run successful: deck generated
Exit code: 0
Generated RAW path: /path/to/your/dir/rc_lpf_tran.raw
```

> **To use LTspice:** Replace `from nasu.ngspice import Ngspice, ...` with `from nasu.ltspice import LTspice, ...` and change the class declaration to `class RcLowPass(LTspice):`. The same circuit description can then run directly with LTspice.

---

## 6. Troubleshooting

* **Q. ngspice exits unexpectedly on Windows with `can't find the initialization file spinit.`**
  * **A.** Windows ZIP distributions of ngspice may lose track of the initialization file (`spinit`). Set the `NGSPICE_PATH` environment variable to the `share\ngspice` directory inside the extracted folder (see Method A in section 4).
* **Q. `SimulatorConfigError` is raised.**
  * **A.** The path specified explicitly or by an environment variable (`NASU_*_CMD` / `*_COMMAND`) does not exist or is not executable. When `nasu` detects an invalid setting, it reports an error instead of silently falling back to another installation. Check for typos or outdated paths in your environment variables.
