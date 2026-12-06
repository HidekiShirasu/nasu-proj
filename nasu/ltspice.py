"""ltspice.py

LTspice device definitions and simulation command helpers.

The module provides LTspice primitive classes with flexible parameter handling
plus an LTspice top-level backend that writes control decks, invokes LTspice,
and returns RAW file paths for completed analysis requests.
"""

from pathlib import Path

from nasu.core import Block, Node, Part, Part2, Pin, Top
from nasu.execution import run_simulation
from nasu.spice_runner import resolve_simulator
from nasu.spice import (
    _node_ic_directives,
    CCCS as _CCCS,
    CCVS as _CCVS,
    C as _C,
    D as _D,
    ISRC as _ISRC,
    JFET as _JFET,
    K as _K,
    L as _L,
    M as _M,
    O as _O,
    Q as _Q,
    Q4 as _Q4,
    R as _R,
    S as _S,
    Spice,
    SpicePartMixin,
    T as _T,
    VCCS as _VCCS,
    VCVS as _VCVS,
    VSRC as _VSRC,
    W as _W,
)

class C(SpicePartMixin, _C):
    """Two-terminal capacitor primitive for LTspice."""


class D(SpicePartMixin, _D):
    """Two-terminal diode primitive for LTspice."""


class VCVS(SpicePartMixin, _VCVS):
    """Voltage-controlled voltage source primitive for LTspice."""


class ETable(SpicePartMixin, Part):
    """Voltage source defined by an expression and lookup table for LTspice.

    :ivar prefix: SPICE voltage-source prefix.
    :ivar p: Positive output terminal.
    :ivar m: Negative output terminal.
    :ivar inp: Positive input terminal.
    :ivar inm: Negative input terminal.
    :ivar value: Table expression.
    """

    prefix = "E"
    p = Pin("p", 1)
    m = Pin("m", 2)
    inp = Pin("p", 3)
    inm = Pin("m", 4)

    def text(self) -> str:
        """Format the table source value.

        :return: The formatted table value.
        """
        return f"table={self.value}"


class CCCS(SpicePartMixin, _CCCS):
    """Current-controlled current source primitive for LTspice."""


class VCCS(SpicePartMixin, _VCCS):
    """Voltage-controlled current source primitive for LTspice."""


class GValue(SpicePartMixin, Part):
    """Current source with a value expression for LTspice.

    :ivar prefix: SPICE current-source prefix.
    :ivar p: Positive output terminal.
    :ivar m: Negative output terminal.
    :ivar value: Current expression.
    """

    prefix = "G"
    p = Pin("p", 1)
    m = Pin("m", 2)

    def text(self) -> str:
        """Format the behavioral current-source expression.

        :return: The formatted current-source expression.
        """
        return f"value={self.value}"


class CCVS(SpicePartMixin, _CCVS):
    """Current-controlled voltage source primitive for LTspice."""


class ISRC(SpicePartMixin, _ISRC):
    """Two-terminal independent current source primitive for LTspice."""


class JFET(SpicePartMixin, _JFET):
    """Junction field-effect transistor primitive for LTspice."""


class K(SpicePartMixin, _K):
    """Mutual-inductance coupling primitive for LTspice."""


class L(SpicePartMixin, _L):
    """Two-terminal inductor primitive for LTspice."""


class MOSFET(SpicePartMixin, _M):
    """Four-terminal MOSFET primitive for LTspice."""


M = MOSFET


class O(SpicePartMixin, _O):
    """Lossy Transmission Line primitive for LTspice."""


class Q(SpicePartMixin, _Q):
    """Three-terminal bipolar transistor primitive for LTspice."""


class Q4(SpicePartMixin, _Q4):
    """Four-terminal bipolar transistor primitive for LTspice."""


class R(SpicePartMixin, _R):
    """Two-terminal resistor primitive for LTspice."""


class S(SpicePartMixin, _S):
    """Four-terminal voltage-controlled switch primitive for LTspice."""


class T(SpicePartMixin, _T):
    """Four-terminal ideal transformer primitive for LTspice."""


class U(SpicePartMixin, Part2):
    """Uniform RC-line primitive for LTspice.

    :ivar prefix: SPICE device prefix.
    :ivar p: First terminal.
    :ivar m: Second terminal.
    """

    prefix = "U"


class VSRC(SpicePartMixin, _VSRC):
    """Two-terminal independent voltage source primitive for LTspice."""


class W(SpicePartMixin, _W):
    """Two-terminal current-controlled switch primitive for LTspice."""


class IGBT(SpicePartMixin, Part):
    """Insulated-gate bipolar transistor primitive for LTspice.

    :ivar prefix: SPICE device prefix.
    :ivar d: First transistor terminal.
    :ivar g: Gate terminal.
    :ivar s: Third transistor terminal.
    """

    prefix = "Z"
    d = Pin("d", 1)
    g = Pin("g", 2)
    s = Pin("s", 3)


class MESFET(SpicePartMixin, Part):
    """MESFET primitive for LTspice.

    :ivar prefix: SPICE device prefix.
    :ivar d: Drain terminal.
    :ivar g: Gate terminal.
    :ivar s: Source terminal.
    """

    prefix = "Z"
    d = Pin("d", 1)
    g = Pin("g", 2)
    s = Pin("s", 3)


class LTspice(Top):
    """
    Top-level backend that generates and runs LTspice netlists and analysis
    commands.

    :ivar name: Default circuit and output name.
    :ivar library: Model libraries to include.
    :ivar include: Additional files to include.
    :ivar DEFAULT_NC_R: Default NC pull-down resistance.
    :ivar simulation: Registered simulator settings.
    :ivar _simulator_kind: Simulator identifier for shared execution.
    :ivar run_simulation: Shared callable for executing an existing deck.
    """

    name = 'ltspice'
    _simulator_kind = "ltspice"
    run_simulation = run_simulation
    library = []
    include = []

    DEFAULT_NC_R: str = '1G'

    def _get_all_blocks_and_parts(self, block=None) -> list:
        """Recursively collect all Block and Part instances across
        hierarchy.

        :param block: Starting block, or None to use the top-level circuit.
        :return: Blocks and parts in traversal order.
        """
        if block is None:
            block = self
        items = [block]
        for child in getattr(block, 'parts', {}).values():
            if isinstance(child, Block):
                items.extend(self._get_all_blocks_and_parts(child))
            elif isinstance(child, Part):
                items.append(child)
        return items

    def _generate_nc_pulldowns(self) -> list[str]:
        """Generate high-resistance dummy pull-down lines for NC pins.

        :return: SPICE resistor lines for declared NC pins.
        """
        nc_lines = []
        visited_pins = set()

        for item in self._get_all_blocks_and_parts():
            pins = []
            if hasattr(item, 'pins') and isinstance(item.pins, dict):
                pins.extend(item.pins.values())
            for attr_name in dir(item):
                val = getattr(item, attr_name, None)
                if isinstance(val, Pin) and val not in pins:
                    pins.append(val)

            for pin in pins:
                if id(pin) in visited_pins:
                    continue
                visited_pins.add(id(pin))

                if getattr(pin, 'is_nc', False):
                    owner_refdes = getattr(item, 'refdes', None) or 'TOP'
                    dummy_node = f"NC_{owner_refdes}_{pin.name}"
                    res_name = f"R_NC_{owner_refdes}_{pin.name}"

                    r_val = getattr(pin, 'nc_r', None) or self.DEFAULT_NC_R

                    if pin.node is None:
                        dummy_node_obj = Node(self, (), name=dummy_node)
                        dummy_node_obj.resolved_name = dummy_node
                        pin.node = dummy_node_obj
                        pin._nc_dummy_node = dummy_node_obj

                    nc_lines.append(f"{res_name} {dummy_node} 0 {r_val}")

        return nc_lines

    @classmethod
    def is_available(cls, executable=None):
        """Check whether an LTspice executable is available.

        :param executable: Optional explicit simulator executable or command.
        :return: True if the simulator command is available.
        """
        prefix, _ = resolve_simulator("ltspice", executable, Path.cwd().resolve())
        return prefix is not None

    def _run(self, cmd_line: str, suffix: str, *, executable=None, base_dir=None,
             work_dir=None, dry_run=False, strict=None, timeout=None) -> str | None:
        """Generate and run one LTspice analysis deck.

        :param cmd_line: Analysis command to add to the generated deck.
        :param suffix: Suffix used in generated filenames.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        fname = f"{self.name}_{suffix}.cir"

        netlist = self.create_netlist()
        netlist.append(cmd_line)
        netlist.append('.end')

        from nasu.execution import run_generated
        raw_name = f"{self.name}_{suffix}.raw"
        result = run_generated(self, "ltspice", netlist, fname, raw_name, executable=executable,
                               base_dir=base_dir, work_dir=work_dir, dry_run=dry_run,
                               strict=strict, timeout=timeout)
        if result.dry_run:
            return None
        return raw_name if result.work_dir == Path.cwd().resolve() else str((result.work_dir / raw_name).resolve())
        
    def create_netlist(self) -> list[str]:
        """Build the complete LTspice netlist including NC pull-down
        resistors.

        :return: Generated netlist lines.
        """
        netlist = []
        netlist += self.show_title()
        netlist += self.show_library()
        netlist += self.show_include()
        netlist += self.show_simulation_setting()

        self._check_nc_connections()
        nc_lines = self._generate_nc_pulldowns()
        net, model = self.show_parts()
        for m in model.keys():
            if isinstance(model[m], list):
                netlist.extend(model[m])
            else:
                netlist.append(model[m])
        netlist.extend(net)

        netlist.extend(_node_ic_directives(self))

        if nc_lines:
            netlist.append(
                "* --- No-Connect (NC) Dummy Pull-downs ---"
                )
            netlist.extend(nc_lines)

        return netlist

    def show_library(self):
        """Return .lib statements for libraries.

        :return: Library directive lines.
        """
        data = []
        libs = (
            [self.library]
            if isinstance(self.library, str)
            else self.library
            )
        for d in libs:
            data.append(f".lib {d}")
        return data

    def show_include(self):
        """Return .inc statements for include files.

        :return: Include directive lines.
        """
        data = []
        incs = (
            [self.include]
            if isinstance(self.include, str)
            else self.include
            )
        for d in incs:
            data.append(f".inc {d}")
        return data

    def note(self, note=''):
        """Add a note or comment to the LTspice control list.

        :param note: Note text to add to the simulation settings.
        :return: None.
        """
        self.add_list(f"{note}")

    def tran(self, tstep, tstop, tstart=0, *, executable=None, base_dir=None, work_dir=None,
             dry_run=False, strict=None, timeout=None):
        """Run transient analysis.

        :param tstep: Transient output time step.
        :param tstop: Transient stop time.
        :param tstart: Transient output start time.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        str_param = f"{tstep} {tstop} {tstart}"
        result_filename = self._run(f".tran {str_param}", "tran", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def tran_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
                 dry_run=False, strict=None, timeout=None):
        """.TRAN — Perform a Nonlinear Transient Analysis

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        result_filename = self._run(f".tran {str_param}", "tran", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def net_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
                dry_run=False, strict=None, timeout=None):
        """.NET - Compute Network Parameters in a .AC Analysis

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        result_filename = self._run(f".net {str_param}", "net", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def noise(
        self,
        src,
        out,
        ref='0',
        sweep_type='LIN',
        points=10,
        start_freq='10',
        stop_freq='1MEG',
        *, executable=None, base_dir=None, work_dir=None, dry_run=False, strict=None, timeout=None,
        ):
        """Run noise analysis.

        :param src: Input source used for the noise analysis.
        :param out: Noise output node.
        :param ref: Noise output reference node.
        :param sweep_type: Frequency sweep type such as LIN, DEC, or OCT.
        :param points: Number of sweep points or points per interval.
        :param start_freq: Starting frequency.
        :param stop_freq: Ending frequency.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        str_param = (
            f"v({out},{ref}) {src} {sweep_type} "
            f"{points} {start_freq} {stop_freq}"
            )

        result_filename = self._run(f".noise {str_param}", "noise", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def noise_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
                  dry_run=False, strict=None, timeout=None):
        """.NOISE — Perform a Noise Analysis

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        result_filename = self._run(f".noise {str_param}", "noise", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def ac(
        self,
        sweep_type='LIN',
        points=10,
        start_freq='10',
        stop_freq='1MEG',
        *, executable=None, base_dir=None, work_dir=None, dry_run=False, strict=None, timeout=None,
        ):
        """Run AC sweep analysis.

        :param sweep_type: Frequency sweep type such as LIN, DEC, or OCT.
        :param points: Number of sweep points or points per interval.
        :param start_freq: Starting frequency.
        :param stop_freq: Ending frequency.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        str_param = f"{sweep_type} {points} {start_freq} {stop_freq}"
        result_filename = self._run(f".ac {str_param}", "ac", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def ac_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
               dry_run=False, strict=None, timeout=None):
        """.AC — Perform an Small Signal AC Analysis Linearized About the DC Operating Point

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        result_filename = self._run(f".ac {str_param}", "ac", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def dc_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
               dry_run=False, strict=None, timeout=None):
        """.DC — Perform a DC Source Sweep Analysis

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        result_filename = self._run(f".dc {str_param}", "dc", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def dc_lin(self, var_name, start, stop, step, nest=(), *, executable=None, base_dir=None,
               work_dir=None, dry_run=False, strict=None, timeout=None):
        """Run linear DC sweep analysis.

        :param var_name: Source or parameter to sweep.
        :param start: Sweep start value.
        :param stop: Sweep stop value.
        :param step: Sweep step parameter.
        :param nest: Additional nested sweep fields.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        str_param = f"LIN {var_name} {start} {stop} {step}"
        for p in nest:
            str_param += f" {p}"
        result_filename = self._run(f".dc {str_param}", "DC_LIN", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def dc_oct(self, var_name, start, stop, step, nest=(), *, executable=None, base_dir=None,
               work_dir=None, dry_run=False, strict=None, timeout=None):
        """Add octave-spaced DC sweep statement.

        :param var_name: Source or parameter to sweep.
        :param start: Sweep start value.
        :param stop: Sweep stop value.
        :param step: Sweep step parameter.
        :param nest: Additional nested sweep fields.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        str_param = f"OCT {var_name} {start} {stop} {step}"
        for p in nest:
            str_param += f" {p}"
        result_filename = self._run(f".dc {str_param}", "DC_OCT", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def dc_dec(self, var_name, start, stop, step, nest=(), *, executable=None, base_dir=None,
               work_dir=None, dry_run=False, strict=None, timeout=None):
        """Add decade-spaced DC sweep statement.

        :param var_name: Source or parameter to sweep.
        :param start: Sweep start value.
        :param stop: Sweep stop value.
        :param step: Sweep step parameter.
        :param nest: Additional nested sweep fields.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        str_param = f"DEC {var_name} {start} {stop} {step}"
        for p in nest:
            str_param += f" {p}"
        result_filename = self._run(f".dc {str_param}", "DC_DEC", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def dc_list(self, var_name, values='', nest=(), *, executable=None, base_dir=None,
                work_dir=None, dry_run=False, strict=None, timeout=None):
        """Add explicit value list DC sweep statement.

        :param var_name: Source or parameter to sweep.
        :param values: Space-separated sweep values.
        :param nest: Additional nested sweep fields.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        str_param = f"{var_name} LIST {values}"
        for p in nest:
            str_param += f" {p}"
        result_filename = self._run(f".dc {str_param}", "DC_LIST", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def four_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
                 dry_run=False, strict=None, timeout=None):
        """.FOUR — Compute a Fourier Component after a .TRAN Analysis

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        result_filename = self._run(f".four {str_param}", "four", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def tf_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
               dry_run=False, strict=None, timeout=None):
        """.TF — Find the DC Small Signal Transfer Function

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        result_filename = self._run(f".tf {str_param}", "tf", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def op(self, *, executable=None, base_dir=None, work_dir=None,
           dry_run=False, strict=None, timeout=None):
        """Add DC Operationg Point statement.

        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The RAW path string, or None for a dry run.
        """
        result_filename = self._run(f".op", ".op", executable=executable, base_dir=base_dir,
                                    work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
        return result_filename

    def func(self, value):
        """Add function definition statement.

        :param value: Directive text to add to the simulation settings.
        :return: None.
        """
        self.add_list(f".func {value}")

    def ic(self, value):
        """Add initial condition statement.

        :param value: Directive text to add to the simulation settings.
        :return: None.
        """
        self.add_list(f".ic {value}")