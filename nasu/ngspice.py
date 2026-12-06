"""ngspice.py: Ngspice simulator backend implementation."""

from pathlib import Path
import warnings
from typing import Any, List, Optional, Sequence, Union

from nasu.core import Part, Pin, Top, Block, Node
from nasu.execution import run_simulation
from nasu.spice_runner import (
    ArtifactMovedError, DryRunError, SpiceExecutionError, expand_tokens,
    make_context, resolve_simulator, run_process,
)
from nasu.spice import (
    _node_ic_directives,
    SpicePartMixin,
    CCCS as _CCCS,
    CCVS as _CCVS,
    ISRC as _ISRC,
    VCVS as _VCVS,
    VCCS as _VCCS,
    VSRC as _VSRC,
    C as _C,
    D as _D,
    JFET as _JFET,
    K as _K,
    L as _L,
    M as _M,
    O as _O,
    Q as _Q,
    Q4 as _Q4,
    R as _R,
    S as _S,
    T as _T,
    W as _W,
)

# ==============================================================================
# Backend Component Primitives
# ==============================================================================

class R(_R, SpicePartMixin):
    """ngspice resistor primitive."""


class C(_C, SpicePartMixin):
    """ngspice capacitor primitive."""


class L(_L, SpicePartMixin):
    """ngspice inductor primitive."""


class K(_K, SpicePartMixin):
    """ngspice mutual inductance primitive."""


class S(_S, SpicePartMixin):
    """ngspice voltage switch primitive."""


class W(_W, SpicePartMixin):
    """ngspice current switch primitive."""


class VSRC(_VSRC, SpicePartMixin):
    """ngspice voltage source primitive."""


class ISRC(_ISRC, SpicePartMixin):
    """ngspice current source primitive."""


class VCCS(_VCCS, SpicePartMixin):
    """ngspice VCCS primitive."""


class VCVS(_VCVS, SpicePartMixin):
    """ngspice VCVS primitive."""


class CCCS(_CCCS, SpicePartMixin):
    """ngspice CCCS primitive."""


class CCVS(_CCVS, SpicePartMixin):
    """ngspice CCVS primitive."""


class T(_T, SpicePartMixin):
    """ngspice transformer primitive."""


class O(_O, SpicePartMixin):
    """Lossy Transmission Line primitive for ngspice."""


class U(SpicePartMixin, Part):
    """Uniform RC-line primitive for ngspice.

    :ivar prefix: SPICE device prefix.
    :ivar p: First line terminal.
    :ivar m: Second line terminal.
    :ivar g: Common terminal.
    """

    prefix = "U"

    p = Pin("n1", 1)
    m = Pin("n2", 2)
    g = Pin("n3", 3)


class D(_D, SpicePartMixin):
    """ngspice diode primitive."""


class Q(_Q, SpicePartMixin):
    """ngspice BJT primitive."""


class Q4(_Q4, SpicePartMixin):
    """ngspice 4-terminal BJT primitive."""


class JFET(_JFET, SpicePartMixin):
    """ngspice JFET primitive."""


class MESFET(Part, SpicePartMixin):
    """ngspice MESFET device extension.

    :ivar prefix: SPICE device prefix.
    :ivar d: Drain terminal.
    :ivar g: Gate terminal.
    :ivar s: Source terminal.
    """

    prefix = "Z"
    d = Pin("nd", 1)
    g = Pin("ng", 2)
    s = Pin("ns", 3)


class M(_M, SpicePartMixin):
    """ngspice MOSFET primitive."""


# ==============================================================================
# Simulator Extensions
# ==============================================================================

class ETable(Part):
    """ngspice table-defined voltage source extension.

    :ivar prefix: SPICE voltage-source prefix.
    :ivar p: Positive output terminal.
    :ivar m: Negative output terminal.
    :ivar params: Deferred table format and arguments.
    """

    prefix = "E"
    p = Pin("p", 1)
    m = Pin("m", 2)


class GValue(Part, SpicePartMixin):
    """ngspice behavioral current-source extension.

    :ivar prefix: SPICE current-source prefix.
    :ivar p: Positive output terminal.
    :ivar m: Negative output terminal.
    :ivar params: Current-source expression parameters.
    """

    prefix = "G"
    p = Pin("p", 1)
    m = Pin("m", 2)

    def text(self) -> str:
        """Format the behavioral current-source expression.

        :return: The formatted current-source expression.
        """
        return f"value = '{super().text()}'"


class BSRC(Part):
    """ngspice arbitrary non-linear behavioral source (ASRC).

    :ivar prefix: SPICE behavioral-source prefix.
    :ivar p: Positive output terminal.
    :ivar m: Negative output terminal.
    :ivar expr: Behavioral expression.
    :ivar mode: Output mode, ``V`` or ``I``.
    """

    prefix = "B"
    p = Pin("p", 1)
    m = Pin("m", 2)

    def __init__(self, parent: Any, parameters: Sequence[Any] = (), refdes: str = "Auto") -> None:
        """Create a behavioral source.

        :param parent: Containing block or circuit.
        :param parameters: Parameters used to configure the component.
        :param refdes: Reference designator or ``Auto``.
        :return: None.
        """
        self.expr = ""
        self.mode = "V"
        super().__init__(parent, parameters, refdes)

    def model(self, parameters: Sequence[Any]) -> None:
        """Parse the behavioral source mode and expression.

        :param parameters: Parameters used to configure the component.
        :return: None.
        """
        if len(parameters) == 1:
            self.expr = str(parameters[0])
            self.mode = "V"
        elif len(parameters) == 2:
            mode = str(parameters[0]).upper()
            if mode not in ("V", "I"):
                raise ValueError(f"ASRC mode must be 'V' or 'I', got '{mode}'")
            self.mode = mode
            self.expr = str(parameters[1])
        else:
            raise ValueError("BSRC expects parameters: [mode('V'|'I')] expression")

    def text(self) -> str:
        """Format the behavioral source mode and expression.

        :return: The formatted mode and expression.
        """
        return f"{self.mode}='{self.expr}'"


# ==============================================================================
# Execution Deck Classes
# ==============================================================================

class ResultData:
    """Build ngspice measurement decks for a previously saved raw file.

    :ivar name: Base name of the analysis RAW file.
    :ivar context: Execution context associated with the analysis, if any.
    :ivar simulation_result: Analysis execution result, if any.
    :ivar cmd: Measurement deck command lines.
    :ivar _top: Circuit owning this result, if associated.
    :ivar _raw_moved: Whether the analysis RAW file was organized.
    """

    def __init__(self, name):
        """Create a result helper for the raw file identified by ``name``.

        :param name: Base name of the analysis RAW file.
        :return: None.
        """
        self.name = name
        self.context = None
        self.simulation_result = None
        self._top = None
        self._raw_moved = False
        self.cmd = []
        self.clear()

    @property
    def is_dry_run(self):
        """Check whether the analysis was a dry run.

        :return: True if the associated analysis was a dry run.
        """
        return self.simulation_result is not None and self.simulation_result.dry_run

    @property
    def succeeded(self):
        """Check whether the analysis process succeeded.

        :return: True if the analysis executed successfully.
        """
        return (self.simulation_result is not None and self.simulation_result.executed
                and not self.simulation_result.timed_out
                and self.simulation_result.returncode == 0)

    @property
    def returncode(self):
        """Return the analysis process exit code.

        :return: The process exit code, or None if unavailable.
        """
        return None if self.simulation_result is None else self.simulation_result.returncode

    def clear(self):
        """Reset the command list to a raw-file loading control block.

        :return: None.
        """
        self.cmd = [f"{self.name}", ".control", f"load {self.name}.raw"]

    def run(self, *, timeout=None) -> str:
        """Write and execute the measurement deck with ngspice.

        :param timeout: Maximum run time in seconds, or None.
        :return: The measurement log path.
        """
        if self.is_dry_run:
            raise DryRunError("Cannot measure a dry-run result")
        if self.simulation_result is not None and not self.succeeded:
            raise SpiceExecutionError("Cannot measure a failed analysis", self.simulation_result)
        if self._raw_moved:
            raise ArtifactMovedError("The analysis RAW file has been organized")
        context = self.context or make_context("ngspice", None, None, None, False)
        if context.dry_run:
            raise DryRunError("Cannot run measurements in dry-run mode")
        raw = (context.work_dir / f"{self.name}.raw").resolve()
        if self.context is not None and not raw.is_relative_to(context.work_dir):
            raise ValueError("Measurement RAW must be inside the work directory")
        if not raw.is_file():
            raise FileNotFoundError(raw)
        if self.simulation_result is not None and self.simulation_result.raw_path is None:
            warnings.warn("The analysis RAW file could not be verified and may be stale",
                          RuntimeWarning, stacklevel=2)
        fname = f"{self.name}_meas.cir"
        f_output_name = f"{self.name}_meas.log"
        self.cmd += [".endc", ".end"]
        deck = (context.work_dir / fname).resolve()
        if self.context is not None and not deck.is_relative_to(context.work_dir):
            raise ValueError("Measurement deck must be inside the work directory")
        with deck.open('w') as fw:
            for l in self.cmd:
                fw.write(expand_tokens(f"{l}\n", context))
        if self._top is not None:
            from nasu.execution import _register
            _register(self._top, context, deck, "build", "nasu_written", True)
        log = context.work_dir / f_output_name
        if self._top is not None:
            self._top._planned_artifacts[context.run_id].add(log)
        measurement = run_process(context, deck, timeout=timeout, log=log)
        if self._top is not None and measurement.log_path is not None:
            _register(self._top, context, measurement.log_path, "output", "simulator_known", True)
        return f_output_name if context.work_dir == Path.cwd().resolve() else str(log.resolve())

    def append(self, command: str) -> None:
        """Append a raw SPICE command to the command list.

        :param command: SPICE command to append.
        :return: None.
        """
        self.cmd.append(command)

    def meas_when(
        self,
        analyses,
        result,
        out_variable,
        td=None,
        from_val=None,
        to_val=None,
        cross=None,
        rise=None,
        fall=None,
        ):
        """Append a conditional ``meas ... when`` command.

        :param analyses: Analysis name for the measurement.
        :param result: Name assigned to the measurement result.
        :param out_variable: Output expression used by the measurement.
        :param td: Optional measurement delay.
        :param from_val: Optional start of the measurement interval.
        :param to_val: Optional end of the measurement interval.
        :param cross: Optional crossing count.
        :param rise: Optional rising crossing count.
        :param fall: Optional falling crossing count.
        :return: None.
        """
        s = f"meas {analyses} {result} when {out_variable}"
        if td is not None:
            s += f" TD={td}"
        if from_val is not None:
            s += f" FROM={from_val}"
        if to_val is not None:
            s += f" TO={to_val}"
        if cross is not None:
            s += f" CROSS={cross}"
        if rise is not None:
            s += f" RISE={rise}"
        if fall is not None:
            s += f" FALL={fall}"
        self.cmd.append(s)

    def meas_find_at(self, analyses, result, out_variable, at):
        """Append a measurement that finds a value at a specified time.

        :param analyses: Analysis name for the measurement.
        :param result: Name assigned to the measurement result.
        :param out_variable: Output expression used by the measurement.
        :param at: Independent-variable value at which to find the result.
        :return: None.
        """
        s = f"meas {analyses} {result} find {out_variable} AT={at}"
        self.cmd.append(s)


class Ngspice(Top):
    """Top-level backend that generates and runs ngspice control decks.

    :ivar name: Default circuit and output name.
    :ivar library: Model libraries to include.
    :ivar include: Additional files to include.
    :ivar DEFAULT_NC_R: Default NC pull-down resistance.
    :ivar simulation: Registered simulator settings.
    :ivar _simulator_kind: Simulator identifier for shared execution.
    :ivar run_simulation: Shared callable for executing an existing deck.
    """

    name = 'ngspice'
    _simulator_kind = "ngspice"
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
        """Generate high-resistance dummy pull-down lines for NC pins to
        prevent floating node errors in SPICE.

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

    def create_netlist(self) -> list[str]:
        """Build the complete ngspice netlist deck as a list of lines.

        :return: Generated netlist lines.
        """
        netlist = []
        netlist.append(f"* Top Netlist: {self.name}")
        netlist += self.show_library()
        netlist += self.show_include()

        self._check_nc_connections()
        nc_pulldowns = self._generate_nc_pulldowns()
        net, model = self.show_parts()
        for m in model.keys():
            if isinstance(model[m], list):
                netlist.extend(model[m])
            else:
                netlist.append(model[m])
        netlist.extend(net)

        netlist.extend(_node_ic_directives(self))

        if nc_pulldowns:
            netlist.append(
                "* --- No-Connect (NC) Dummy Pull-down Resistors ---"
                )
            netlist.extend(nc_pulldowns)

        netlist += self.show_simulation_setting()
        return netlist

    def show_library(self):
        """Return ``.lib`` directives for the configured model libraries.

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
        """Return ``.inc`` directives for the configured include files.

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
        """Add a comment or control note to the simulation settings.

        :param note: Note text to add to the simulation settings.
        :return: None.
        """
        self.add_list(f"{note}")

    def _execute_analysis(self, netlist, fname, result_name, **options):
        """Run a generated analysis and create its measurement helper.

        :param netlist: Generated netlist lines to execute.
        :param fname: Generated deck filename.
        :param result_name: Base name for the analysis result.
        :param options: Execution options forwarded to the runner.
        :return: The analysis measurement helper.
        """
        from nasu.execution import run_generated
        result = run_generated(self, "ngspice", netlist, fname, f"{result_name}.raw", **options)
        data = ResultData(result_name)
        data.context = result.context
        data.simulation_result = result
        data._top = self
        self._result_data[result.context.run_id].append(data)
        return data

    @classmethod
    def is_available(cls, executable=None):
        """Check whether an ngspice executable is available.

        :param executable: Optional explicit simulator executable or command.
        :return: True if the simulator command is available.
        """
        prefix, _ = resolve_simulator("ngspice", executable, Path.cwd().resolve())
        return prefix is not None

    def _analysis_netlist(self) -> list[str]:
        """Build the deck lines shared by all analysis commands.

        :return: Shared netlist lines without analysis commands.
        """
        netlist = []
        netlist += self.show_title()
        netlist += self.show_library()
        netlist += self.show_include()
        netlist += self.show_simulation_setting()

        self._check_nc_connections()
        nc_pulldowns = self._generate_nc_pulldowns()

        net, model = self.show_parts()
        for m in model.keys():
            if isinstance(model[m], list):
                netlist.extend(model[m])
            else:
                netlist.append(model[m])
        netlist.extend(net)

        netlist.extend(_node_ic_directives(self))

        if nc_pulldowns:
            netlist.append(
                "* --- No-Connect (NC) Dummy Pull-down Resistors ---"
                )
            netlist.extend(nc_pulldowns)
        return netlist

    def _run(self, cmd_line: str, suffix: str, write_vectors: str = "", *,
             executable=None, base_dir=None, work_dir=None, dry_run=False,
             strict=None, timeout=None):
        """Run one analysis command and return its measurement helper.

        :param cmd_line: The ngspice analysis command, such as ``TRAN ...``.
        :param suffix: The suffix of the deck, RAW, and result names.
        :param write_vectors: Optional vectors appended to the ``write`` command.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        fname = f"{self.name}_{suffix}.cir"
        netlist = self._analysis_netlist()
        netlist.append('.control')
        netlist.append(cmd_line)
        write_line = f"write {self.name}_{suffix}.raw"
        if write_vectors:
            write_line += f" {write_vectors}"
        netlist.append(write_line)
        netlist.append('.endc')
        netlist.append('.end')

        return self._execute_analysis(netlist, fname, f"{self.name}_{suffix}", executable=executable,
                                      base_dir=base_dir, work_dir=work_dir, dry_run=dry_run,
                                      strict=strict, timeout=timeout)

    def tran(self, tstep, tstop, tstart=0, tmax=None, uic=False, *,
             executable=None, base_dir=None, work_dir=None, dry_run=False, strict=None, timeout=None):
        """Run a transient analysis and return its measurement helper.

        :param tstep: Transient output time step.
        :param tstop: Transient stop time.
        :param tstart: Transient output start time.
        :param tmax: Optional maximum transient integration step.
        :param uic: Whether to use initial conditions without a DC operating point.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        tran_param = f"{tstep} {tstop} {tstart}"
        if tmax is not None:
            tran_param += f" {tmax}"
        if uic:
            tran_param += " uic"
        return self.tran_str(tran_param, executable=executable, base_dir=base_dir,
                             work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)

    def tran_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
                 dry_run=False, strict=None, timeout=None):
        """TRAN - Perform a transient analysis.

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        return self._run(f"TRAN {str_param}", "tran", executable=executable, base_dir=base_dir,
                         work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)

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
        """Run a noise analysis and return its measurement helper.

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
        :return: The analysis measurement helper.
        """
        str_param = (
            f"v({out},{ref}) {src} {sweep_type} "
            f"{points} {start_freq} {stop_freq}"
            )
        return self.noise_str(str_param, executable=executable, base_dir=base_dir,
                              work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)

    def noise_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
                  dry_run=False, strict=None, timeout=None):
        """NOISE - Perform a noise analysis.

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        return self._run(f"NOISE {str_param}", "NOISE", "noise1.all noise2.all",
                         executable=executable, base_dir=base_dir, work_dir=work_dir,
                         dry_run=dry_run, strict=strict, timeout=timeout)

    def ac(
        self,
        sweep_type='LIN',
        points=10,
        start_freq='10',
        stop_freq='1MEG',
        *, executable=None, base_dir=None, work_dir=None, dry_run=False, strict=None, timeout=None,
        ):
        """Run an AC frequency sweep and return its measurement helper.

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
        :return: The analysis measurement helper.
        """
        str_param = f"{sweep_type} {points} {start_freq} {stop_freq}"
        return self.ac_str(str_param, executable=executable, base_dir=base_dir,
                           work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)

    def ac_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
               dry_run=False, strict=None, timeout=None):
        """AC - Perform a small-signal AC analysis.

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        return self._run(f"AC {str_param}", "AC", executable=executable, base_dir=base_dir,
                         work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)

    def dc_lin(self, var_name, start, stop, step, nest=(), *,
               executable=None, base_dir=None, work_dir=None, dry_run=False, strict=None, timeout=None):
        """Run a linear DC sweep and return its measurement helper.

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
        :return: The analysis measurement helper.
        """
        str_param = f"{var_name} {start} {stop} {step}"
        for p in nest:
            str_param += f" {p}"
        return self.dc_str(str_param, executable=executable, base_dir=base_dir,
                           work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)

    def dc_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
               dry_run=False, strict=None, timeout=None):
        """DC - Perform a DC source sweep analysis.

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        return self._run(f"DC {str_param}", "DC", executable=executable, base_dir=base_dir,
                         work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)

    def op(self, *, executable=None, base_dir=None, work_dir=None,
           dry_run=False, strict=None, timeout=None):
        """Run a DC operating point analysis.

        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        return self._run("OP", "OP", executable=executable, base_dir=base_dir,
                         work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)

    def tf_str(self, str_param: str, *, executable=None, base_dir=None, work_dir=None,
               dry_run=False, strict=None, timeout=None):
        """TF - Find the DC small-signal transfer function.

        :param str_param: Analysis argument text, excluding the command name.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        return self._run(f"TF {str_param}", "TF", executable=executable, base_dir=base_dir,
                         work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)

    def four(self, freq, var_list=(), n=9, *, tran, executable=None, base_dir=None,
             work_dir=None, dry_run=False, strict=None, timeout=None):
        """Run a transient analysis followed by a Fourier analysis.

        :param tran: Transient parameters, e.g. ``"1u 10m"``; Fourier needs a transient result.
        :param freq: Fourier fundamental frequency.
        :param var_list: Variables to analyze.
        :param n: Number of Fourier frequency components.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        return self.four_str(f"{freq} {' '.join(str(p) for p in var_list)}", tran, n,
                             executable=executable, base_dir=base_dir, work_dir=work_dir,
                             dry_run=dry_run, strict=strict, timeout=timeout)

    def four_str(self, str_param: str, tran: str, n=9, *, executable=None, base_dir=None,
                 work_dir=None, dry_run=False, strict=None, timeout=None):
        """FOURIER - Run TRAN then Fourier analysis.

        :param str_param: Analysis argument text, excluding the command name.
        :param tran: Transient analysis argument text run before Fourier analysis.
        :param n: Number of Fourier frequency components.
        :param executable: Optional explicit simulator executable or command.
        :param base_dir: Base directory for relative paths.
        :param work_dir: Execution directory, or None to use the base directory.
        :param dry_run: Whether to generate the deck without launching the simulator.
        :param strict: Whether a nonzero exit raises; None uses the environment setting.
        :param timeout: Maximum run time in seconds, or None.
        :return: The analysis measurement helper.
        """
        cmd = f"TRAN {tran}\nset nfreqs={n}\nFOURIER {str_param}"
        return self._run(cmd, "FOUR", executable=executable, base_dir=base_dir,
                         work_dir=work_dir, dry_run=dry_run, strict=strict, timeout=timeout)
    def func(self, value):
        """Add a user-defined ngspice function statement.

        :param value: Directive text to add to the simulation settings.
        :return: None.
        """
        self.add_list(f"FUNC {value}")

    def ic(self, value):
        """Add an initial-condition statement to the simulation settings.

        :param value: Directive text to add to the simulation settings.
        :return: None.
        """
        self.add_list(f"IC {value}")