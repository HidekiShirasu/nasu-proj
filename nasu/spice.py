"""spice.py: Shared SPICE primitives, parameter mixins, and simulator-independent circuit helpers."""

from typing import Any, List, Optional, Sequence, Union

from nasu.core import Block, Node, Part, Part2, Pin, Top
from nasu.doctor import diagnose_simulator


# ==============================================================================
# 1. Device Parameter Parsing Mixins
# ==============================================================================

_VALUE_UNSET = object()


def _node_ic_directives(top: Top) -> list[str]:
    """Render initial conditions from the already-resolved root net map."""
    return [
        f".ic V({name})={net.initial_condition}"
        for name, net in sorted(top.netlist.items())
        if net.initial_condition is not None
    ]


class SpicePartMixin:
    """Generic mixin to handle all spice device parameter syntaxes.

    Supports positional values/expressions, ``*args`` for syntax blocks (e.g.
    PULSE, TABLE, POLY), and ``**kwargs`` for key=value parameters, flags,
    and sequences.

    :ivar value: Primary component value as a string.
    :ivar extra_args: Additional positional SPICE fields.
    :ivar kwargs: Named SPICE options and flags.
    """

    def __init__(self, parent, value=_VALUE_UNSET, refdes="Auto", *args, **kwargs):
        """Store SPICE fields and initialize the component.

        :param parent: Containing block or circuit.
        :param value: Primary value, or a sequence of positional fields.
        :param refdes: Reference designator or ``Auto``.
        :param args: Additional positional SPICE fields.
        :param kwargs: Named SPICE parameters and flags.
        :return: None.
        :raises TypeError: If physical is supplied as a keyword argument.
        """
        if "physical" in kwargs:
            raise TypeError(
                "physical cannot be specified as a constructor argument; "
                "define it as a class or instance attribute instead"
            )

        if value is _VALUE_UNSET:
            value = getattr(type(self), "value", "")

        if isinstance(value, (tuple, list)):
            if len(value) > 0:
                args = tuple(value[1:]) + args
                value = value[0]
            else:
                value = ""

        self.value = str(value)
        self.extra_args = args
        self.kwargs = kwargs

        for key, val in kwargs.items():
            setattr(self, key, val)
            
        super().__init__(parent, parameters=(), refdes=refdes)

    def text(self) -> str:
        """Format the stored value, extra fields, and named options.

        :return: Space-separated SPICE parameter text.
        """
        fields = []

        if self.value != "":
            fields.append(str(self.value))

        for arg in self.extra_args:
            fields.append(str(arg))

        for key, val in self.kwargs.items():
            if val is True:
                fields.append(key)
            elif val is False or val is None:
                continue
            elif isinstance(val, (list, tuple)):
                val_str = ", ".join(str(v) for v in val)
                fields.append(f"{key}={val_str}")
            else:
                fields.append(f"{key}={val}")

        return " ".join(fields)


# ==============================================================================
# 3. Base Circuit Backend Class
# ==============================================================================

class Spice(Top):
    """Base circuit class shared by SPICE simulator backends.

    :ivar name: Circuit name.
    :ivar library: Model libraries to include.
    :ivar include: Additional files to include.
    :ivar DEFAULT_NC_R: Default NC pull-down resistance.
    :ivar simulation: Registered simulator directives.
    """

    library: Union[str, List[str]] = []
    include: Union[str, List[str]] = []
    DEFAULT_NC_R: str = "1G"

    def __init__(self, name: str = "Auto", parameters: Sequence[Any] = (), *args: Any, **kwargs: Any) -> None:
        """Initialize a top-level SPICE circuit.

        :param name: Circuit name.
        :param parameters: Accepted for compatibility; not used by this constructor.
        :param args: Additional accepted positional arguments.
        :param kwargs: Additional accepted keyword arguments.
        :return: None.
        """
        super().__init__()
        self.name = name

    def circuit(self, parameters: Sequence[Any] = ()) -> None:
        """Build circuit connections in subclasses.

        :param parameters: Optional construction parameters.
        :return: None.
        """
        pass

    def _get_all_blocks_and_parts(self, block: Optional[Block] = None) -> List[Any]:
        """Recursively collect all blocks and parts in the circuit hierarchy.

        :param block: Starting block, or None to start at this circuit.
        :return: Blocks and parts in traversal order.
        """
        if block is None:
            block = self
        items: List[Any] = [block]
        for child in getattr(block, "parts", {}).values():
            if isinstance(child, Block):
                items.extend(self._get_all_blocks_and_parts(child))
            elif isinstance(child, Part):
                items.append(child)
        return items

    def _generate_nc_pulldowns(self) -> List[str]:
        """Generate high-resistance pull-downs for declared NC pins.

        :return: SPICE resistor lines for NC pins.
        """
        nc_lines = []
        visited_pins = set()

        for item in self._get_all_blocks_and_parts():
            pins = []
            if hasattr(item, "pins") and isinstance(item.pins, dict):
                pins.extend(item.pins.values())
            for attr_name in dir(item):
                value = getattr(item, attr_name, None)
                if isinstance(value, Pin) and value not in pins:
                    pins.append(value)

            for pin in pins:
                if id(pin) in visited_pins:
                    continue
                visited_pins.add(id(pin))

                if getattr(pin, "is_nc", False):
                    owner_refdes = getattr(item, "refdes", None) or "TOP"
                    dummy_node = f"NC_{owner_refdes}_{pin.name}"
                    resistor_name = f"R_NC_{owner_refdes}_{pin.name}"
                    resistance = getattr(pin, "nc_r", None) or self.DEFAULT_NC_R

                    if pin.node is None:
                        dummy_node_obj = Node(self, (), name=dummy_node)
                        dummy_node_obj.resolved_name = dummy_node
                        pin.node = dummy_node_obj
                        pin._nc_dummy_node = dummy_node_obj

                    nc_lines.append(
                        f"{resistor_name} {dummy_node} 0 {resistance}"
                    )

        return nc_lines

    def show_library(self) -> List[str]:
        """Return .lib directives for configured model libraries.

        :return: Library directive lines.
        """
        libraries = [self.library] if isinstance(self.library, str) else self.library
        return [f".lib {library}" for library in libraries]

    def show_include(self) -> List[str]:
        """Return .inc directives for configured include files.

        :return: Include directive lines.
        """
        includes = [self.include] if isinstance(self.include, str) else self.include
        return [f".inc {include}" for include in includes]

    def note(self, note: str = "") -> None:
        """Add a comment or note to the simulation settings.

        :param note: Note text, optionally already prefixed with ``*``.
        :return: None.
        """
        self.add_list(f"*{note}" if note and not note.startswith("*") else note)

    # --- Standard SPICE Analysis & Control Directives ---

    def dc_lin(self, var_name: str, start: Union[float, str], stop: Union[float, str], step: Union[float, str]) -> None:
        """Add a linear DC sweep command.

        :param var_name: Source or parameter to sweep.
        :param start: Sweep start value.
        :param stop: Sweep stop value.
        :param step: Sweep increment.
        :return: None.
        """
        self.add_list(f".dc {var_name} {start} {stop} {step}")

    def dc_oct(self, var_name: str, start: Union[float, str], stop: Union[float, str], step: Union[float, str], nest: Sequence[Any] = ()) -> None:
        """Add an octave DC sweep command.

        :param var_name: Source or parameter to sweep.
        :param start: Sweep start value.
        :param stop: Sweep stop value.
        :param step: Sweep step parameter.
        :param nest: Additional nested sweep fields.
        :return: None.
        """
        s = f".dc OCT {var_name} {start} {stop} {step}"
        for p in nest:
            s += f" {p}"
        self.add_list(s)

    def dc_dec(self, var_name: str, start: Union[float, str], stop: Union[float, str], step: Union[float, str], nest: Sequence[Any] = ()) -> None:
        """Add a decade DC sweep command.

        :param var_name: Source or parameter to sweep.
        :param start: Sweep start value.
        :param stop: Sweep stop value.
        :param step: Sweep step parameter.
        :param nest: Additional nested sweep fields.
        :return: None.
        """
        s = f".dc DEC {var_name} {start} {stop} {step}"
        for p in nest:
            s += f" {p}"
        self.add_list(s)

    def dc_list(self, var_name: str, values: str = '', nest: Sequence[Any] = ()) -> None:
        """Add a list-based DC sweep command.

        :param var_name: Source or parameter to sweep.
        :param values: Space-separated sweep values.
        :param nest: Additional nested sweep fields.
        :return: None.
        """
        s = f".dc {var_name} LIST {values}"
        for p in nest:
            s += f" {p}"
        self.add_list(s)

    def four(self, freq: Union[float, str], var_list: Sequence[str] = (), n: int = 9) -> None:
        """Add a Fourier analysis directive.

        :param freq: Fundamental frequency.
        :param var_list: Output variables to analyze.
        :param n: Number of harmonics.
        :return: None.
        """
        s = f".four {freq} {n}"
        for p in var_list:
            s += f" {p}"
        self.add_list(s)

    def func(self, value: str) -> None:
        """Add a function definition directive.

        :param value: Function definition text.
        :return: None.
        """
        self.add_list(f".func {value}")

    def ic(self, value: str) -> None:
        """Add an initial condition directive.

        :param value: Initial-condition text.
        :return: None.
        """
        self.add_list(f".ic {value}")


# ==============================================================================
# 4. Standard Base SPICE Component Primitives (Prefix and Pins Only)
# ==============================================================================

class C(Part2):
    """Two-terminal capacitor primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: First terminal.
    :ivar m: Second terminal.
    """
    prefix = "C"


class D(Part):
    """Two-terminal diode primitive.

    :ivar prefix: SPICE device prefix.
    :ivar a: Anode terminal.
    :ivar k: Cathode terminal.
    """
    prefix = "D"
    a = Pin("a", 1)
    k = Pin("k", 2)


class JFET(Part):
    """Junction field-effect transistor primitive.

    :ivar prefix: SPICE device prefix.
    :ivar d: Drain terminal.
    :ivar g: Gate terminal.
    :ivar s: Source terminal.
    """
    prefix = "J"
    d = Pin("d", 1)
    g = Pin("g", 2)
    s = Pin("s", 3)


class K(Part):
    """Mutual-inductance coupling primitive.

    :ivar prefix: SPICE device prefix.
    """
    prefix = "K"


class L(Part2):
    """Two-terminal inductor primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: First terminal.
    :ivar m: Second terminal.
    """
    prefix = "L"


class M(Part):
    """Four-terminal MOSFET primitive.

    :ivar prefix: SPICE device prefix.
    :ivar d: Drain terminal.
    :ivar g: Gate terminal.
    :ivar s: Source terminal.
    :ivar b: Bulk terminal.
    """
    prefix = "M"
    d = Pin("d", 1)
    g = Pin("g", 2)
    s = Pin("s", 3)
    b = Pin("b", 4)


class O(Part):
    """Lossy transmission line primitive.

    :ivar prefix: SPICE device prefix.
    :ivar ap: First port positive terminal.
    :ivar am: First port negative terminal.
    :ivar bp: Second port positive terminal.
    :ivar bm: Second port negative terminal.
    """

    prefix = "O"
    ap = Pin("n1", 1)
    am = Pin("n2", 2)
    bp = Pin("n3", 3)
    bm = Pin("n4", 4)


class Q(Part):
    """Three-terminal bipolar transistor primitive.

    :ivar prefix: SPICE device prefix.
    :ivar c: Collector terminal.
    :ivar b: Base terminal.
    :ivar e: Emitter terminal.
    """
    prefix = "Q"
    c = Pin("c", 1)
    b = Pin("b", 2)
    e = Pin("e", 3)


class Q4(Part):
    """Four-terminal bipolar transistor primitive with substrate pin.

    :ivar prefix: SPICE device prefix.
    :ivar c: Collector terminal.
    :ivar b: Base terminal.
    :ivar e: Emitter terminal.
    :ivar blk: Substrate terminal.
    """
    prefix = "Q"
    c = Pin("c", 1)
    b = Pin("b", 2)
    e = Pin("e", 3)
    blk = Pin("blk", 4)


class R(Part2):
    """Two-terminal resistor primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: First terminal.
    :ivar m: Second terminal.
    """
    prefix = "R"


class S(Part):
    """Four-terminal voltage-controlled switch primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: Positive switched terminal.
    :ivar m: Negative switched terminal.
    :ivar inp: Positive control terminal.
    :ivar inm: Negative control terminal.
    """
    prefix = "S"
    p = Pin("p", 1)
    m = Pin("m", 2)
    inp = Pin("inp", 3)
    inm = Pin("inm", 4)


class T(Part):
    """Four-terminal ideal transformer primitive.

    :ivar prefix: SPICE device prefix.
    :ivar ap: First port positive terminal.
    :ivar am: First port negative terminal.
    :ivar bp: Second port positive terminal.
    :ivar bm: Second port negative terminal.
    """
    prefix = "T"
    ap = Pin("ap", 1)
    am = Pin("am", 2)
    bp = Pin("bp", 3)
    bm = Pin("bm", 4)


class W(Part):
    """Two-terminal current-controlled switch primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: Positive switched terminal.
    :ivar m: Negative switched terminal.
    """
    prefix = "W"
    p = Pin("p", 1)
    m = Pin("m", 2)


class VCVS(Part):
    """Voltage-controlled voltage source primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: Positive output terminal.
    :ivar m: Negative output terminal.
    :ivar inp: Positive control terminal.
    :ivar inm: Negative control terminal.
    """
    prefix = "E"
    p = Pin("p", 1)
    m = Pin("m", 2)
    inp = Pin("inp", 3)
    inm = Pin("inm", 4)


class VCCS(Part):
    """Voltage-controlled current source primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: Positive output terminal.
    :ivar m: Negative output terminal.
    :ivar inp: Positive control terminal.
    :ivar inm: Negative control terminal.
    """
    prefix = "G"
    p = Pin("p", 1)
    m = Pin("m", 2)
    inp = Pin("inp", 3)
    inm = Pin("inm", 4)


class CCCS(Part):
    """Current-controlled current source primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: Positive output terminal.
    :ivar m: Negative output terminal.
    """
    prefix = "F"
    p = Pin("p", 1)
    m = Pin("m", 2)


class CCVS(Part):
    """Current-controlled voltage source primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: Positive output terminal.
    :ivar m: Negative output terminal.
    """
    prefix = "H"
    p = Pin("p", 1)
    m = Pin("m", 2)


class ISRC(Part2):
    """Two-terminal independent current source primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: Positive terminal.
    :ivar m: Negative terminal.
    """
    prefix = "I"


class VSRC(Part2):
    """Two-terminal independent voltage source primitive.

    :ivar prefix: SPICE device prefix.
    :ivar p: Positive terminal.
    :ivar m: Negative terminal.
    """
    prefix = "V"