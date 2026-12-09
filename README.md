# NASU (Netlist Automation for Schematics-agnostic Unification) 🍆

**A programmable analog circuit design framework in Python, liberated from graphical schematic tools.**

`NASU` leverages Python's object-oriented capabilities to replace conventional visual schematic entry with clean, reusable, and maintainable code. It automates the generation of SPICE netlists for `ngspice` and `LTspice`, as well as `KiCad` netlists for PCB layout. It also automatically detects installed simulators and handles OS-specific differences when running simulations (`v0.1.0+`).

---

## 🌟 Name & Origin

* **N** : Netlist
* **A** : Automation
* **S** : Schematics-agnostic (Tool-independent)
* **U** : Unification (Multi-simulator output integration)

> **Background:** Analog circuit design has long relied on graphical schematic editors, which suffer from a lack of inter-tool compatibility. Designers spend significant time learning different software or migrating component symbol libraries. NASU addresses this by decoupling design from proprietary schematic editors and unifying output formats through code.

---

## 💡 Core Philosophy & Features

1. **Complete Separation of Components and Connections**
   * Moves away from component-centric SPICE syntax (e.g., `R1 NIN N1 10`).
   * Separates component instantiations from net connections by introducing the concept of **Nodes**. Intermediate net names (like `N1`, `N2`) are automatically generated and hidden, keeping the codebase clean.

2. **High Reusability via Python's Flexibility**
   * Uses class inheritance (`Block`, `Top`) for intuitive hierarchical modeling.
   * Allows parameter sweeping, multi-channel replication, and template customization using simple loops and standard Python arithmetic.

3. **Backend-Agnostic Output (Multi-Backend)**
   * A single Python script can generate netlists for `ngspice`, `LTspice`, or `KiCad`.

4. **Automated Simulator Discovery**
   * Automatically detects `ngspice` and `LTspice` across Windows, macOS, and Linux (including Wine for LTspice on Linux), with support for explicit environment overrides (`NASU_NGSPICE_CMD`, `NASU_LTSPICE_CMD`) and per-call `executable` arguments.
   * Includes the `nasu.doctor` diagnostic module (`python -m nasu.doctor`) to verify simulator availability and paths.

---

## 🚀 Quick Start

1. **Clone and create a virtual environment:**

   ```bash
   git clone https://github.com/HidekiShirasu/nasu-proj.git
   cd nasu-proj
   python3 -m venv .venv
   # Windows (PowerShell): .\.venv\Scripts\Activate.ps1
   # macOS / Linux:        source .venv/bin/activate
   ```

2. **Install the `nasu-proj` distribution:**

   ```bash
   python -m pip install --upgrade pip
   python -m pip install -e .
   ```

The distribution name is `nasu-proj`; its importable Python package is `nasu` (for example, `import nasu.core`).

3. **Check simulator detection:**

   ```bash
   python -m nasu.doctor
   ```

For detailed installation instructions, custom simulator path configuration, and troubleshooting, see [SETUP.md](SETUP.md).

---

## 🛠 Directory Structure

```text
nasu-proj/
├── nasu/                    # NASU core package (core.py, ngspice.py, ltspice.py, doctor.py, etc.)
├── examples/                # Circuit definition scripts and test cases
├── docs/                    # User manual and coding guideline
├── pyproject.toml           # Package metadata, optional dependencies, and build config
├── requirements.txt         # Notes that there are no required third-party runtime dependencies
├── .gitignore               # Excludes generated files, caches, virtual environments, and local settings
├── SETUP.md                 # Setup and installation guide
├── README.md                # Project documentation
└── nasu_llm_context.txt     # Bundled context (manual, source, and examples) for generative AI
```

`requirements.txt` documents that NASU has no required third-party runtime dependencies. Optional dependencies are defined in `pyproject.toml`; see [SETUP.md](SETUP.md) for installation instructions. `.gitignore` keeps generated simulator output, Python caches, virtual environments, build artifacts, and local settings such as `.env` out of version control.

---

## Use of Generative AI

Generative AI is used in the creation of this project's code and manuals. The author verifies and tests the generated code.

You can also use generative AI to assist with circuit generation in NASU. By providing `nasu_llm_context.txt` to a generative AI tool beforehand, it can understand NASU's syntax, design rules, and example code. Once loaded, you can prompt the AI with the circuit you want to build, and it will generate the corresponding NASU code. Do not share confidential design information with external generative AI services. Simulate or otherwise verify any generated code as needed.

---

## License and Third-Party Software

NASU is licensed under the [MIT License](LICENSE).

NASU is a wrapper that invokes external simulators installed separately in the user's environment. It does not bundle or redistribute simulator executables, manufacturer-provided SPICE model libraries, or KiCad itself. ngspice, LTspice, and KiCad are independent software products, each subject to the license terms of its respective distributor:

* [ngspice licensing information](https://github.com/ngspice/ngspice/blob/master/COPYING)
* [LTspice license agreement](https://ltspicehelpmanual.azurewebsites.net/licenseagreementdisclaimer.htm?agt=index)
* [KiCad licensing information](https://www.kicad.org/about/licenses/)

Note: LTspice is a registered trademark of Analog Devices, Inc. This project is an independent open-source tool and is not affiliated with Analog Devices, the KiCad development team, or the ngspice development team.