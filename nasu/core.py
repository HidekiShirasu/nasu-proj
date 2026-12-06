"""core.py: Netlist Architecture for Schematic-less Unification (NASU)
core object model.

Core object model for building hierarchical circuit netlists.
The module separates component definitions from electrical connectivity.  A
``Part`` owns pins, a ``Node`` groups Pins into an electrical connection, and
a ``Block`` contains reusable Parts and child Blocks.  ``Top`` is the
root object used by simulator-specific backends.
"""
__version__ = '0.1.0'
__docformat__ = 'restructuredtext en'

import math
import os
import re
import sys
from functools import partial
from itertools import count
from typing import Any


_pin_creation_counter = count()


def _capture_source_location():
    """Find the first caller location outside NASU's implementation.

    :return: A mapping containing the caller's file basename and line number,
        or ``None`` if no external caller can be identified.
    """
    package_dir = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))
    tests_dir = os.path.normcase(os.path.join(package_dir, "tests"))
    package_name = os.path.basename(package_dir)
    stdlib_dir = os.path.normcase(os.path.dirname(os.path.abspath(os.__file__)))

    frame = sys._getframe(1)
    while frame is not None:
        filename = frame.f_code.co_filename

        if os.path.basename(filename).lower() == "__main__.py":
            filename = frame.f_globals.get("__file__") or filename

        if filename and not filename.startswith("<"):
            filename = os.path.abspath(filename)
            normalized_filename = os.path.normcase(filename)
            module_name = frame.f_globals.get("__name__", "")
            basename = os.path.basename(filename).lower()

            is_in_package = (
                normalized_filename == package_dir
                or normalized_filename.startswith(package_dir + os.sep)
            )
            is_test_code = (
                normalized_filename == tests_dir
                or normalized_filename.startswith(tests_dir + os.sep)
                or module_name in (f"{package_name}.tests",)
                or module_name.startswith(f"{package_name}.tests.")
            )
            is_nasu_internal = is_in_package and not is_test_code

            is_internal = (
                is_nasu_internal
                or normalized_filename.startswith(stdlib_dir + os.sep)
                or "site-packages" in normalized_filename
                or module_name.startswith(("debugpy", "pydevd"))
                or basename.startswith(("debugpy", "pydevd"))
                or basename in ("runpy.py", "pytest", "unittest")
            )

            if not is_internal:
                return {
                    "file": os.path.basename(filename),
                    "line": frame.f_lineno,
                }
        frame = frame.f_back

    return None


def _parse_refdes_number(refdes: str, prefix: str) -> tuple[int, bool] | None:
    """Parse a numbered reference designator.

    :param refdes: The reference designator to parse.
    :param prefix: The expected component prefix.
    :return: A tuple containing the numeric suffix and whether the manual
        collision marker is present, or ``None`` if the string does not match.
    """
    match = re.fullmatch(
        rf"{re.escape(prefix)}(\d+)(M)?",
        refdes,
        flags=re.IGNORECASE,
    )
    if match is None:
        return None
    return int(match.group(1)), match.group(2) is not None


def divide_multiline(string_line):
    """Split a netlist statement into SPICE continuation lines.

    :param string_line: The complete statement to wrap.
    :return: A list of strings, with continuation lines prefixed by ``+``.
    :rtype: list[str]
    """
    max_column = 70
    split_lines = string_line.split()
    lines = []
    line = ''
    
    for split_item in split_lines:
        if len(line) + len(split_item) < max_column:
            line += f"{split_item} "
        else:
            lines.append(line.strip())
            line = f"+ {split_item} "
            
    lines.append(line.strip())
    return [l for l in lines if l]

class DeviceModel:
    """Store a SPICE model definition.

    :ivar name: SPICE model name.
    :ivar model_type: SPICE model type.
    :ivar parameters: Model parameter mapping.
    :ivar source_location: Optional source location metadata.
    """

    def __init__(
        self, model_name, model_type, parameters, source_location=None
    ):
        """Create a model description used during netlist generation.

        :param model_name: The SPICE model identifier.
        :param model_type: The SPICE device model type.
        :param parameters: A mapping of model parameter names to values.
        :param source_location: Optional source file and line metadata.
        :return: None.
        """
        self.name = model_name
        self.model_type = model_type
        self.parameters = parameters
        self.source_location = source_location


class Pin:
    """Represent one electrical terminal of a Part or Block.

    :ivar name: Terminal name.
    :ivar number: Terminal number used for output ordering.
    :ivar part: Owning component, if any.
    :ivar node: Resolved node, or None before assignment.
    :ivar is_nc: Whether the terminal is declared unconnected.
    :ivar nc_r: Optional NC pull-down resistance.
    :ivar _nc_dummy_node: Synthetic node created for an NC pull-down.
    :ivar _creation_order: Stable ordering token for otherwise identical pins.
    """
    name = ''
    node = None
    part = None
    number = 0

    def __init__(self, name: str, number: int | str = 0, parent=None):
        """Initialize a Pin with its display name,
        terminal number, and owner.

        :param name: The pin's display name.
        :param number: The pin's terminal number or identifier.
        :param parent: The owning component, if the pin is attached to one.
        :return: None.
        """
        self.name = name
        self.part = parent
        self.number = number
        # Distinguish pins with identical owner, number, and name without
        # relying on object identity or set iteration order.
        self._creation_order = next(_pin_creation_counter)
        # Track whether this terminal is intentionally left unconnected.
        self.is_nc: bool = False
        self.nc_r: str | None = None
        self._nc_dummy_node: Node | None = None

    def __repr__(self):
        """Return the resolved net name, or the pin name before resolution.

        :return: The resolved net name when assigned, otherwise the pin name
            or ``"Pin()"`` for an unnamed pin.
        """
        if self.node is None:
            return self.name or "Pin()"
        return self.node.resolved_name or self.name

    def __setstate__(self, state):
        """Restore a copied or unpickled pin with a distinct ordering token.

        :param state: The serialized instance state.
        :return: None.
        """
        # Copies and unpickled pins are distinct objects, so their ordering
        # tokens must not be inherited from the original instance.
        if isinstance(state, tuple):
            attributes, slots = state
            if attributes is not None:
                self.__dict__.update(attributes)
            if slots is not None:
                for name, value in slots.items():
                    setattr(self, name, value)
        else:
            self.__dict__.update(state)
        self._creation_order = next(_pin_creation_counter)


class Net:
    """Represent a resolved electrical net and its member objects.

    :ivar name: Resolved net name.
    :ivar node_list: Nodes associated with this net.
    :ivar pin_list: Pins associated with this net.
    :ivar initial_condition: Initial condition selected for this net, if any.
    """
    name = ''
    node_list = []
    pin_list = []

    def __init__(self, name, initial_condition=None):
        """Create an empty net with the supplied output name.

        :param name: The resolved name to use for this net.
        :param initial_condition: Initial condition selected during resolution.
        :return: None.
        """
        self.name = name
        self.initial_condition = initial_condition
        self.node_list = []
        self.pin_list = []

    def add(self, p):
        """Add a pin or node to this net.

        :param p: A :class:`Pin` or :class:`Node` to associate with the net.
        :return: None.
        :raises TypeError: If ``p`` is neither a pin nor a node.
        """
        if isinstance(p, Pin):
            self.pin_list.append(p)
        elif isinstance(p, Node):
            self.node_list.append(p)
        else:
            print("instance error")
            raise TypeError(f"Invalid net element type: {type(p)}")


class _UnionFind:
    """Group connected objects without changing the original circuit graph.

    :ivar _parents: Mapping from objects to their group parents.
    :ivar _sizes: Group sizes used to balance unions.
    """

    def __init__(self):
        """Initialize an empty disjoint-set structure.

        :return: None.
        """
        self._parents = {}
        self._sizes = {}

    def add(self, item):
        """Register an object as a separate group if it is not present.

        :param item: The hashable object to register.
        :return: None.
        """
        if item not in self._parents:
            self._parents[item] = item
            self._sizes[item] = 1

    def find(self, item):
        """Return the representative, compressing the path for reuse.

        :param item: A registered object whose group representative is needed.
        :return: The representative object for ``item``'s group.
        """
        parent = self._parents[item]
        if parent is not item:
            self._parents[item] = self.find(parent)
        return self._parents[item]

    def union(self, first, second):
        """Merge two groups, attaching the smaller tree to the larger one.

        :param first: An object in the first group.
        :param second: An object in the second group.
        :return: None.
        """
        self.add(first)
        self.add(second)
        first_root = self.find(first)
        second_root = self.find(second)
        if first_root is second_root:
            return
        if self._sizes[first_root] < self._sizes[second_root]:
            first_root, second_root = second_root, first_root
        self._parents[second_root] = first_root
        self._sizes[first_root] += self._sizes[second_root]

    def groups(self):
        """Group connected objects by their internal representative.

        :return: A view of the groups, each represented by a list of objects.
        """
        groups = {}
        for item in self._parents:
            groups.setdefault(self.find(item), []).append(item)
        return groups.values()


class Node:
    """Connect Pins and other nodes into one electrical connection.

    :ivar parent: Containing block or top-level circuit.
    :ivar name: Declared or automatically generated node name.
    :ivar resolved_name: Net name selected during resolution.
    :ivar pin_list: Directly declared pins and nodes.
    :ivar lock: Traversal guard used by legacy recursive operations.
    :ivar z_ic: Initial-condition value, if specified.
    :ivar source_location: Location of this declaration.
    :ivar source_locations: Locations associated with the resolved node.
    :ivar _declared_source_locations: Locations recorded before resolution.
    :ivar _declared_ic: Initial condition declared on this node.
    :ivar _is_explicit: Whether a name was explicitly declared.
    :ivar _auto_number: Automatically assigned node number, if any.
    :ivar _open_fallback_pins: Pins assigned to this OPEN fallback.
    :ivar _is_open_fallback: Whether this node is an OPEN fallback.
    :ivar _canonical_node: Node that owns this declaration's connections.
    """
    name = ''
    resolved_name = ''
    pin_list = None
    lock = 0
    z_ic = None

    def __init__(self, parent, connections, name='Auto'):
        """Create a node under ``parent`` for the supplied connections.

        :param parent: The containing :class:`Block` or :class:`Top`.
        :param connections: One pin/node or an iterable of pins and nodes.
        :param name: An explicit net name, ``'0'`` for ground, or ``'Auto'``.
        :return: None.
        """
        self.parent = parent
        self.source_location = _capture_source_location()
        self.source_locations = [self.source_location]
        self._declared_source_locations = [self.source_location]
        self._declared_ic = None
        self._is_explicit = name != 'Auto'
        self._auto_number = None
        self._open_fallback_pins = set()
        self._is_open_fallback = False
        self.pin_list = set()
        if isinstance(connections, (tuple, list, set)):
            connection_items = connections
        else:
            connection_items = (connections,)

        # ---------------------------------------------------------------------
        # Pre-validate intentionally unconnected pins.
        # Check if any pin is marked as NC before registering or 
        # auto-numbering.
        # ---------------------------------------------------------------------
        for p in connection_items:
            if getattr(p, 'is_nc', False):
                part_refdes = getattr(getattr(p, 'part', None), 'refdes', '')
                raise RuntimeError(
                    f"Pin '{part_refdes}.{getattr(p, 'name', '')}' is declared "
                    "as NC and cannot be connected to a Node."
                    )

        # A previous generation may have assigned an unconnected pin to the
        # shared OPEN fallback. A later real connection must remove that
        # artificial edge instead of joining all remaining open pins to it.
        if name != 'OPEN':
            for pin in connection_items:
                if not isinstance(pin, Pin):
                    continue
                fallback = pin.node
                if (
                    isinstance(fallback, Node)
                    and pin in fallback._open_fallback_pins
                ):
                    fallback.pin_list.discard(pin)
                    fallback._open_fallback_pins.remove(pin)
                    pin.node = None
                    if (
                        fallback._is_open_fallback
                        and not fallback.pin_list
                    ):
                        fallback.parent.nodes.pop(fallback.name, None)
                        fallback.parent.pre_defined_nodes.discard(
                            fallback.name
                        )
                        
        for item in connection_items:
            if (
                isinstance(parent, Top)
                and isinstance(item, Node)
                and item.parent
                is not parent
                ):
                target_name = getattr(item, 'name', str(item))
                print(
                    f"WARNING: Connecting Node object '{target_name}'"
                    "directly in top-level. "
                    "Using Block pins (e.g., block.pPin) is recommended"
                    " for clean encapsulation."
                    )
        if name == '0':
            self.name = '0'
            if self.name in parent.nodes:
                n = parent.nodes['0']
            else:
                self.resolved_name = '0'
                parent.nodes[self.name] = self
                n = self
        else:
            if name == 'Auto':
                num = parent.last_node_number + 1
                self.name = "n%02d" % num
                self._auto_number = num
                parent.last_node_number = num
            else:
                if name in parent.nodes:
                    print(
                        f"WARNING : Node name {name} is already defined."
                        " Merged with existing node"
                        )
                self.name = name
            if parent.refdes:
                self.name = f"{self.name}_{parent.refdes}"

            # Reuse existing node's pin_list if the node name already exists
            # in parent
            if self.name in parent.nodes:
                n = parent.nodes[self.name]
                self.pin_list = n.pin_list
                self.resolved_name = n.resolved_name
            else:
                parent.nodes[self.name] = self
                n = self
        if name != "Auto":
            parent.pre_defined_nodes.update((self.name,))

        # Add pins to the node's pin_list.
        # Node binding and net name propagation across hierarchical blocks are
        # deferred to assign_net_name().
        for p in connection_items:
            n.pin_list.add(p)
        self._canonical_node = n
        if n is not self:
            # A user can explicitly reuse an automatically generated name.
            # Preserve that declaration when choosing a merged net's name.
            n._is_explicit = n._is_explicit or self._is_explicit
            n.source_locations.extend(self.source_locations)
            n._declared_source_locations.extend(self.source_locations)

    def restruct(self, parent_node=None):
        """Flatten nested node relationships into terminal pin relationships.

        :param parent_node: The parent node used while recursively flattening,
            or ``None`` when this node is the root of the traversal.
        :return: A set of terminal pins when called recursively, or an empty
            set after this root node has absorbed its terminal pins.
        """
        flg_return = 0
        return_nodes = set()
        c = len(self.pin_list)
        if (c == 1) and (parent_node is not None):
            if parent_node in self.pin_list:
                flg_return = flg_return or 1
        if self.lock == 1:
            flg_return = flg_return or 1

        if flg_return == 0:
            self.lock = 1
            for p in self.pin_list:
                if isinstance(p, Node):
                    if parent_node is None:
                        pins = p.restruct(self)
                    else:
                        pins = p.restruct(parent_node)
                    return_nodes.update(pins)
                else:
                    return_nodes.add(p)
            if parent_node is None:
                self.pin_list = return_nodes
                return_nodes = set()
            else:
                self.pin_list = {parent_node}
        self.lock = 0
        return return_nodes

    def assign_net_name(self, name=None):
        """Resolve and propagate the SPICE name for this electrical net.

        :param name: Optional explicit name to use during propagation.
        :return: The resolved net name.
        """
        if self.lock == 1:
            print("ERROR This node is already called")
        self.lock = 1
        for p in self.pin_list:
            if isinstance(p, Pin):
                # First encounter: bind pin to this node and establish net name
                if p.node is None:
                    p.node = self
                    if self.resolved_name == '':
                        if name is None:
                            self.resolved_name = self.name
                        else:
                            self.resolved_name = name
                # Subsequent encounter (e.g., inside Block): inherit top-level
                # net name
                else:
                    self.resolved_name = p.node.resolved_name
            else:
                self.resolved_name = p.assign_net_name(name)
        self.lock = 0
        return self.resolved_name

    def ic(self, value):
        """Store an initial-condition value for simulator output.

        :param value: The initial-condition value to assign to this node.
        :return: None.
        """
        self.z_ic = value
        self._canonical_node.z_ic = value
        self._canonical_node._declared_ic = value

    def __repr__(self):
        """Return the resolved net name or the declared node name.

        :return: The resolved name when available, otherwise the declared
            name.
        """
        return self.resolved_name or self.name


class Component:
    """Common base class for Parts and Blocks.

    :ivar prefix: Reference-designator prefix.
    :ivar parent: Containing block, or None for a root component.
    :ivar pins: Instance pins keyed by terminal number.
    :ivar refdes: Assigned reference designator.
    :ivar source_location: Source location of the component declaration.
    """

    prefix = 'X'

    def __init__(
        self,
        parent: "Block | None",
        refdes: str = "Auto",
    ) -> None:
        """Set the component identity and register it with its parent.

        :param parent: The containing block, or ``None`` for a root component.
        :param refdes: The explicit reference designator or ``"Auto"`` for
            automatic numbering.
        :return: None.
        """
        self.parent = parent
        self.pins: dict[int | str, Pin] = {}
        self.source_location = _capture_source_location()
        is_auto = isinstance(refdes, str) and refdes.casefold() == "auto"

        if parent is None:
            self.refdes: str | None = None if is_auto else refdes
            return

        prefix = str(self.prefix)
        prefix_key = prefix.upper()
        used_numbers = parent._used_refdes_numbers.setdefault(prefix_key, set())

        if is_auto:
            next_number = parent._last_refdes_numbers.get(prefix_key, 0) + 1
            while next_number in used_numbers:
                next_number += 1
            refdes = f"{prefix}{next_number:02d}"
            parent._last_refdes_numbers[prefix_key] = next_number
            used_numbers.add(next_number)
            parent.last_part_number += 1
        else:
            parsed_number = _parse_refdes_number(refdes, prefix)
            if parsed_number is not None:
                number, has_manual_marker = parsed_number
                if number in used_numbers:
                    print(
                        f"WARNING: Refdes number {prefix}{number} is already "
                        "used in this parent circuit."
                    )
                    if has_manual_marker:
                        raise ValueError(
                            f"Cannot append the manual-collision marker to "
                            f"refdes '{refdes}' more than once."
                        )
                    refdes = f"{refdes}M"
                else:
                    used_numbers.add(number)

        if parent.refdes:
            refdes = f"{refdes}_{parent.refdes}"

        if refdes in parent.parts:
            raise ValueError(
                f"Refdes '{refdes}' is already defined in this parent circuit."
            )
        self.refdes = refdes
        parent.parts[self.refdes] = self

    def _clone_pins(self) -> None:
        """Clone class-level pin templates and register them on the instance.

        :return: None.
        """
        for attr_name in dir(self):
            attr = getattr(self, attr_name)
            if isinstance(attr, Pin):
                setattr(self, attr_name, Pin(attr.name, attr.number, self))
                attr = getattr(self, attr_name)
                self.pins[attr.number] = attr


class Block(Component):
    """Reusable hierarchical circuit container.

    :ivar prefix: Default reference-designator prefix.
    :ivar parts: Child parts and blocks keyed by reference designator.
    :ivar nodes: Nodes declared in this block.
    :ivar pins: External instance pins.
    :ivar netlist: Resolved nets visible in this block.
    :ivar models: Device models declared in this block.
    :ivar pre_defined_nodes: Explicitly named nodes.
    :ivar last_part_number: Number of automatically assigned parts.
    :ivar last_node_number: Last automatically assigned node number.
    :ivar _used_refdes_numbers: Reserved numbers by component prefix.
    :ivar _last_refdes_numbers: Last automatic number by component prefix.
    """
    prefix = 'X'
    parts = {}
    nodes = {}
    pins = {}
    netlist = None
    last_part_number = 0
    last_node_number = 0

    def __init__(
        self,
        parent: "Block | None",
        parameters: Any = (),
        refdes: str = "Auto",
    ) -> None:
        """Register the block with its parent and build its circuit.

        :param parent: The containing block, or ``None`` for a root block.
        :param parameters: Values passed to pin assignment and the circuit
            construction hook.
        :param refdes: The explicit reference designator or ``"Auto"`` for
            automatic numbering.
        :return: None.
        """
        self.parts = {}
        self.nodes = {}
        self.netlist = {}
        self.models = []
        self.pre_defined_nodes = set()
        self.last_part_number = 0
        self.last_node_number = 0
        self._used_refdes_numbers: dict[str, set[int]] = {}
        self._last_refdes_numbers: dict[str, int] = {}

        if not isinstance(parameters, tuple):
            parameters = (parameters,)

        super().__init__(parent, refdes)
        self.assign_pin(parameters)
        self.circuit(parameters)

    def assign_pin(self, parameters):
        """Clone class-level pin templates for this block instance.

        :param parameters: Construction parameters supplied to the block.
        :return: None.
        """
        self._clone_pins()

    def circuit(self, parameters):
        """Build the internal circuit; subclasses override this hook.

        :param parameters: Values supplied when the block was constructed.
        :return: None.
        """
        pass

    def _node_contains_pin(self, current_node, target_pin, visited=None):
        """Check recursively whether a node graph contains a pin.

        :param current_node: The node from which to begin the search.
        :param target_pin: The pin whose presence is being checked.
        :param visited: Node identifiers already visited during this search.
        :return: ``True`` if the graph contains ``target_pin``, otherwise
            ``False``.
        """
        if visited is None:
            visited = set()
        if id(current_node) in visited:
            return False
        visited.add(id(current_node))
        for item in current_node.pin_list:
            if item is target_pin:
                return True
            if isinstance(item, Node):
                if self._node_contains_pin(item, target_pin, visited):
                    return True
        return False

    def _pin_is_connected(self, target_pin):
        """Check whether a pin has a real connection in this block.

        :param target_pin: The pin whose connectivity is being checked.
        :return: ``True`` if the pin is connected, otherwise ``False``.
        """
        if target_pin.node is not None and target_pin.node is not target_pin._nc_dummy_node:
            return True
        return any(self._node_contains_pin(current_node, target_pin)
                   for current_node in self.nodes.values())

    def _check_nc_connections(self, parent_path=""):
        """Validate that no intentionally unconnected pin is wired.

        :param parent_path: The hierarchical path of the containing block.
        :return: None.
        :raises RuntimeError: If a pin marked as no-connect is connected.
        """
        block_id = getattr(self, "refdes", None) or ""
        current_path = (
            f"{parent_path} / {block_id}"
            if parent_path and block_id
            else (parent_path or block_id)
        )

        for child_key, child in self.parts.items():
            child_id = getattr(child, "refdes", None) or child_key
            full_child_path = (
                f"{current_path} / {child_id}"
                if current_path
                else child_id
            )

            if hasattr(child, "pins") and isinstance(child.pins, dict):
                for pin in child.pins.values():
                    is_connected = self._pin_is_connected(pin)
                    if getattr(pin, "is_nc", False) and is_connected:
                        raise RuntimeError(
                            f"Pin '{full_child_path}.{pin.name}' is declared "
                            "as NC and cannot be connected to a Node."
                        )

            if isinstance(child, Block):
                child._check_nc_connections(parent_path=current_path)

    def check_open_pins(self, parent_path: str = "") -> None:
        """Assign unconnected child pins to the ``OPEN`` fallback net.

        :param parent_path: The hierarchical path of the containing block.
        :return: None.
        :raises RuntimeError: If a pin marked as no-connect is connected.
        """
        block_id = getattr(self, 'refdes', None) or ''
        current_path = (
            f"{parent_path} / {block_id}"
            if parent_path and block_id
            else (parent_path or block_id)
            )

        for child_key, child in self.parts.items():
            child_id = getattr(child, 'refdes', None) or child_key
            full_child_path = (
                f"{current_path} / {child_id}"
                if current_path
                else child_id
                )

            if hasattr(child, 'pins') and isinstance(child.pins, dict):
                for p in child.pins.values():
                    is_connected = self._pin_is_connected(p)

                    # Raise error if pin is declared as NC but connected
                    if getattr(p, 'is_nc', False) and is_connected:
                        raise RuntimeError(
                            f"Pin '{full_child_path}.{p.name}' is declared "
                            "as NC and cannot be connected to a Node."
                            )

                    # Skip pins intentionally left unconnected.
                    if getattr(p, 'is_nc', False):
                        continue

                    # Unconnected pin (open pin) check
                    if not is_connected:
                        print(
                            f"WARNING: Pin '{full_child_path}.{p.name}' "
                            "is open (unconnected). "
                            "Automatically assigned to 'OPEN' net."
                            )
                        open_name = (
                            f"OPEN_{self.refdes}" if self.refdes else "OPEN"
                        )
                        is_new = open_name not in self.nodes
                        open_node = Node(self, (p,), name='OPEN')
                        fallback = open_node._canonical_node
                        fallback._is_open_fallback = (
                            fallback._is_open_fallback or is_new
                        )
                        fallback._open_fallback_pins.add(p)
                        fallback.assign_net_name('OPEN')

            if isinstance(child, Block):
                child.check_open_pins(parent_path=current_path)

    def create_netlist(self):
        pass

    def show_parts(self, parent_number=''):
        """Generate SPICE component lines and model definitions recursively.

        :param parent_number: Optional hierarchy suffix for generated
            component names.
        :return: A pair containing component lines and model definitions.
        """
        root = self
        while root.parent is not None:
            root = root.parent

        # A parent has already resolved the entire hierarchy when it invokes
        # a child's show_parts(). Reusing that result avoids overwriting an
        # upper-level name or repeatedly emitting conflict warnings.
        if getattr(root, '_rendering_parts', False):
            return self._show_resolved_parts(parent_number)

        self.create_net(parent_number)
        root._rendering_parts = True
        try:
            return self._show_resolved_parts(parent_number)
        finally:
            root._rendering_parts = False

    def _show_resolved_parts(self, parent_number=''):
        """Render components using the resolved circuit connectivity.

        :param parent_number: Optional hierarchy suffix for generated
            component names.
        :return: A pair containing component lines and model definitions.
        """
        data = []
        model = {}
        for mdl in self.models:
            if mdl.name in model:
                print(f"WARNING model {mdl.name} is already defined")
            model[mdl.name] = f".model {mdl.name} {mdl.model_type} "
            for p in mdl.parameters.keys():
                model[mdl.name] += f"{p}={mdl.parameters[p]} "
            model[mdl.name] = divide_multiline(model[mdl.name])
        for p in self.parts.keys():
            if isinstance(self.parts[p], Part):
                if parent_number == '':
                    s = f"{self.parts[p].refdes} "
                    for i in sorted(self.parts[p].pins.keys()):
                        if self.parts[p].pins[i].node is None:
                            print(f"Error {p}.{i} is open pin")
                            self.parts[p].pins[i].node = Node(self, ())
                            self.parts[p].pins[i].node.resolved_name = "OPEN"
                        s += f"{self.parts[p].pins[i].node.resolved_name} "
                else:
                    s = f"{self.parts[p].refdes}_{parent_number} "
                    for i in sorted(self.parts[p].pins.keys()):
                        if self.parts[p].pins[i].node is None:
                            print(f"Error {p}.{i} is open pin")
                            self.parts[p].pins[i].node = Node(self, ())
                            self.parts[p].pins[i].node.resolved_name = "OPEN"
                        s += f"{self.parts[p].pins[i].node.resolved_name}"
                        s += f"_{parent_number} "
                s += self.parts[p].text()
                data.extend(divide_multiline(s))
            elif isinstance(self.parts[p], Block):
                (dd, mm) = self.parts[p].show_parts()
                for d in dd:
                    data.append(d)
                for m in mm.keys():
                    if m in model and model[m] != mm[m]:
                        print(f"WARNING model {m} is already defined")
                    model[m] = mm[m]
            else:
                print("block.show_parts : undefined instance")
        return (data, model)

    def create_net(self, parent_number='') -> dict[str, Net]:
        """Resolve the hierarchy and populate each block's net map.

        :param parent_number: Legacy hierarchy suffix accepted for API
            compatibility.
        :return: The mapping of resolved net names to :class:`Net` objects.
        :raises TypeError: If a node contains an object other than a node or
            pin.
        :raises ValueError: If distinct electrical nets resolve to the same
            name.
        """
        root = self
        while root.parent is not None:
            root = root.parent
        root.check_open_pins()

        blocks = self._collect_net_blocks(root)
        depths = {block: depth for block, depth in blocks}
        connections = self._collect_net_connections(blocks)
        unowned_pins = self._collect_unowned_pins(blocks)
        self._resolve_net_groups(root, blocks, depths, connections, unowned_pins)
        return self.netlist

    @staticmethod
    def _collect_net_blocks(root):
        """Collect the root hierarchy and each block's depth."""
        blocks = []
        pending = [(root, 0)]
        while pending:
            block, depth = pending.pop()
            blocks.append((block, depth))
            children = [
                child for child in block.parts.values()
                if isinstance(child, Block)
            ]
            pending.extend((child, depth + 1) for child in reversed(children))
        return blocks

    @staticmethod
    def _collect_net_connections(blocks):
        """Group connected nodes and pins without modifying their declarations."""
        connections = _UnionFind()
        visited_nodes = set()
        ground = None

        # Inspect the original graph without restructuring it: restructuring
        # mutates Node references and can hide connectivity on a later pass.
        for block, _ in blocks:
            for node in block.nodes.values():
                ground = Block._collect_net_node(
                    node, connections, visited_nodes, ground
                )
        return connections

    @staticmethod
    def _collect_net_node(node, connections, visited_nodes, ground):
        """Add a node's declared connections and return the shared ground."""
        if node in visited_nodes:
            return ground
        visited_nodes.add(node)
        connections.add(node)

        # Named-node aliases share their original connection set but may
        # also be passed directly to another Node by the circuit author.
        canonical = node._canonical_node
        if canonical is not node:
            connections.union(node, canonical)
            ground = Block._collect_net_node(
                canonical, connections, visited_nodes, ground
            )
        if node.name == '0':
            if ground is None:
                ground = node
            else:
                connections.union(ground, node)
        for item in node.pin_list:
            if not isinstance(item, (Node, Pin)):
                raise TypeError(f"Invalid net element type: {type(item)}")
            connections.union(node, item)
            if isinstance(item, Node):
                ground = Block._collect_net_node(
                    item, connections, visited_nodes, ground
                )
        return ground

    @staticmethod
    def _collect_unowned_pins(blocks):
        """Find ownerless pins explicitly reachable from each subtree."""
        # A pin without an owner belongs to each subtree that explicitly
        # reaches it through one of its nodes. Traverse Node references as
        # directed declarations so an unrelated sibling does not inherit it
        # merely because both subtrees share the same electrical net.
        unowned_pins = {block: set() for block, _ in blocks}
        for block, _ in blocks:
            pending = list(block.nodes.values())
            seen = set()
            while pending:
                node = pending.pop()
                if node in seen:
                    continue
                seen.add(node)
                if node._canonical_node is not node:
                    pending.append(node._canonical_node)
                for item in node.pin_list:
                    if isinstance(item, Node):
                        pending.append(item)
                    elif isinstance(item, Pin) and item.part is None:
                        ancestor = block
                        while ancestor is not None:
                            unowned_pins[ancestor].add(item)
                            ancestor = ancestor.parent
        return unowned_pins

    @staticmethod
    def _net_pin_sort_key(pin):
        """Build a stable ordering key for a pin in the hierarchy."""
        # Hierarchical ownership is stable across separately constructed
        # circuits, unlike the address-based default hash of each Pin.
        path = []
        owner = pin.part
        while owner is not None:
            path.append((
                getattr(owner, 'refdes', None) or '',
                type(owner).__qualname__,
            ))
            owner = getattr(owner, 'parent', None)
        return (
            tuple(reversed(path)),
            str(pin.number),
            pin.name,
            pin._creation_order,
        )

    @staticmethod
    def _net_node_sort_key(depths, node):
        """Build a stable ordering key for a node in the hierarchy."""
        return (
            depths[node.parent],
            node.parent.refdes or '',
            node.name,
        )

    @staticmethod
    def _resolve_net_groups(root, blocks, depths, connections, unowned_pins):
        """Resolve each connected group and populate the blocks' net maps."""
        stable_node_key = partial(Block._net_node_sort_key, depths)
        for block, _ in blocks:
            block.netlist = {}

        resolved_names = {}
        for members in connections.groups():
            nodes = [item for item in members if isinstance(item, Node)]
            pins = sorted(
                (item for item in members if isinstance(item, Pin)),
                key=Block._net_pin_sort_key,
            )
            explicit = [node for node in nodes if node._is_explicit]

            # Selection depends on declared names and hierarchy, not the
            # arbitrary representative chosen by the union-find data structure.
            if any(node.name == '0' for node in nodes):
                representative = min(
                    (node for node in nodes if node.name == '0'),
                    key=stable_node_key,
                )
            elif explicit:
                representative = min(
                    explicit,
                    key=lambda node: (
                        depths[node.parent], node.name, stable_node_key(node)
                    ),
                )
            else:
                representative = min(
                    nodes,
                    key=lambda node: (
                        node._auto_number, node.name, stable_node_key(node)
                    ),
                )
            name = representative.name
            if name in resolved_names:
                raise ValueError(
                    "Distinct electrical nets resolve to the same name: "
                    f"{name}"
                )
            resolved_names[name] = representative

            names_by_depth = {}
            for node in explicit:
                if node.name != '0':
                    names_by_depth.setdefault(
                        depths[node.parent], set()
                    ).add(node.name)
            for depth, names in sorted(names_by_depth.items()):
                if len(names) > 1:
                    print(
                        f"WARNING: Conflicting node names at depth {depth}: "
                        f"{', '.join(sorted(names))}; selected {name}."
                    )

            # Start from declarations, not the result of a previous resolve.
            for node in nodes:
                node.z_ic = node._declared_ic
                node.source_locations = list(node._declared_source_locations)

            declared_ics = sorted(
                (node for node in nodes if node._declared_ic is not None),
                key=lambda node: (node.name, stable_node_key(node)),
            )
            if declared_ics:
                value = declared_ics[0]._declared_ic
                if any(
                    node._declared_ic != value for node in declared_ics[1:]
                ):
                    print(
                        f"WARNING: Conflicting initial conditions on {name}; "
                        f"using the value declared on {declared_ics[0].name}."
                    )
                representative.z_ic = value
            else:
                representative.z_ic = None

            # Keep each node's original declarations separate so a subsequent
            # resolution does not repeatedly duplicate aggregated locations.
            representative.source_locations = [
                location
                for node in sorted(nodes, key=stable_node_key)
                for location in node._declared_source_locations
                if node._canonical_node is node
            ]
            for node in nodes:
                node.resolved_name = name
            for pin in pins:
                pin.node = representative

            Block._populate_net_maps(
                root, depths, unowned_pins, name, nodes, pins, representative.z_ic
            )

    @staticmethod
    def _populate_net_maps(root, depths, unowned_pins, name, nodes, pins, initial_condition):
        """Add a resolved net to the root and relevant child blocks."""
        # Include blocks owning a boundary pin even if only an ancestor
        # declares the connecting Node and the block has no local nodes.
        nodes_by_block = {}
        for node in nodes:
            block = node.parent
            while block is not None:
                nodes_by_block.setdefault(block, []).append(node)
                block = block.parent
        for pin in pins:
            owner = pin.part
            while owner is not None:
                if isinstance(owner, Block) and owner in depths:
                    nodes_by_block.setdefault(owner, [])
                owner = getattr(owner, 'parent', None)

        # The root retains the complete graph, including ownerless pins.
        # A child exposes only its own descendants and the ownerless pins
        # explicitly referenced from within its subtree.
        for block, local_nodes in nodes_by_block.items():
            net = block.netlist.setdefault(name, Net(name, initial_condition))
            for node in local_nodes:
                net.add(node)
            for pin in pins:
                if block is root:
                    net.add(pin)
                elif pin.part is None:
                    if pin in unowned_pins[block]:
                        net.add(pin)
                else:
                    owner = pin.part
                    while owner is not None and owner is not block:
                        owner = getattr(owner, 'parent', None)
                    if owner is block:
                        net.add(pin)

    def add_model(self, model_name, model_type, parameters):
        """Register a device model for inclusion in generated netlists.

        :param model_name: The SPICE model identifier.
        :param model_type: The SPICE device model type.
        :param parameters: A mapping of model parameter names to values.
        :return: None.
        """
        self.models.append(
            DeviceModel(
                model_name,
                model_type,
                parameters,
                _capture_source_location(),
            )
        )


class Top(Block):
    """Root circuit container with simulator settings and no parent block.

    :ivar name: Default circuit name.
    :ivar prefix: Default reference-designator prefix.
    :ivar parts: Child parts and blocks keyed by reference designator.
    :ivar nodes: Nodes declared at the top level.
    :ivar netlist: Resolved nets visible at the top level.
    :ivar models: Device models declared at the top level.
    :ivar simulation: Registered simulator statements.
    :ivar pre_defined_nodes: Explicitly named nodes.
    :ivar last_part_number: Number of automatically assigned parts.
    :ivar last_node_number: Last automatically assigned node number.
    :ivar last_context: Most recent execution context, if any.
    :ivar last_result: Most recent simulation result, if any.
    :ivar _used_refdes_numbers: Reserved numbers by component prefix.
    :ivar _last_refdes_numbers: Last automatic number by component prefix.
    :ivar _execution_contexts: Execution contexts indexed by run ID.
    :ivar _artifact_registry: Registered artifacts indexed by run ID.
    :ivar _planned_artifacts: Expected output paths indexed by run ID.
    :ivar _created_artifacts: Confirmed created files indexed by run ID.
    :ivar _result_data: Measurement helpers indexed by run ID.
    :ivar _simulation_sources: Source locations for simulation statements.
    """
    name = ''
    prefix = 'X'
    parts = {}
    nodes = {}
    netlist = None
    last_part_number = 0
    last_node_number = 0

    def __init__(self):
        """Initialize the root circuit and call its ``circuit`` hook.

        :return: None.
        """
        self.last_context = None
        self.last_result = None
        self._execution_contexts = {}
        self._artifact_registry = {}
        self._planned_artifacts = {}
        self._created_artifacts = {}
        self._result_data = {}
        self.simulation = []
        self._simulation_sources = []
        self.parts = {}
        self.nodes = {}
        self.netlist = {}
        self.models = []
        self.pre_defined_nodes = set()
        self.last_part_number = 0
        self.last_node_number = 0
        self._used_refdes_numbers: dict[str, set[int]] = {}
        self._last_refdes_numbers: dict[str, int] = {}
        Component.__init__(self, None, refdes="")
        self.circuit()

    def add_list(self, value):
        """Append a simulator control statement to ``simulation``.

        :param value: The simulator directive or control statement to add.
        :return: None.
        """
        self.simulation.append(value)
        self._simulation_sources.append(_capture_source_location())

    def show_simulation_setting(self):
        """Return the simulator control statements registered for this
        circuit.

        :return: The list of registered simulator statements.
        """
        return self.simulation

    def show_title(self):
            """Convert the class docstring into SPICE title comment lines.

            :return: The title and any additional lines formatted as comments.
            """
            if not self.__doc__:
                return ['nasu circuit']
            
            doc_lines = self.__doc__.strip().split('\n')
            
            if len(doc_lines) == 1:
                return [doc_lines[0]]
            
            lines = [doc_lines[0]]
            for line in doc_lines[1:]:
                lines.append(f"*{line}")
                
            return lines

    def generate_report(
        self,
        md_path="circuit_report.md",
        json_path="circuit_map.json",
        *,
        context=None,
    ):
        """Write a Markdown circuit report and JSON source map.

        :param md_path: Destination path for the Markdown report.
        :param json_path: Destination path for the JSON circuit map.
        :param context: Optional run context used to validate and register
            generated files.
        :return: The value returned by the report-generation utility.
        :raises ValueError: If a destination is outside the permitted
            directories or conflicts with an artifact registered as output.
        """
        from .report import generate_report

        if context is not None:
            from .execution import _validate_context
            from pathlib import Path
            context = _validate_context(self, context)
            for name in (md_path, json_path):
                path = Path(name).resolve()
                if not (path.is_relative_to(context.work_dir) or path.is_relative_to(context.base_dir)):
                    raise ValueError("Report path is outside the permitted directories")
                existing = self._artifact_registry[context.run_id].get(path)
                if existing is not None and existing.category != "build":
                    raise ValueError("Report path is already registered as output")
        result = generate_report(self, md_path, json_path)
        if context is not None:
            from .execution import _register
            _register(self, context, md_path, "build", "nasu_written", True)
            _register(self, context, json_path, "build", "nasu_written", True)
        return result

    def register_artifact(self, path, category, *, context=None):
        """Register an artifact for the current run.

        :param path: Path to the artifact to register.
        :param category: Artifact category, such as ``"build"`` or
            ``"output"``.
        :param context: Optional run context; the current context is used when
            omitted.
        :return: The resolved artifact path.
        """
        from .execution import register_artifact
        return register_artifact(self, path, category, context)

    def organize_artifacts(self, *, build_dir="build", output_dir="output",
                           overwrite=True, context=None):
        """Organize registered artifacts into build and output directories.

        :param build_dir: Destination directory for build artifacts.
        :param output_dir: Destination directory for output artifacts.
        :param overwrite: Whether existing destination files may be replaced.
        :param context: Optional run context; the current context is used when
            omitted.
        :return: An organization result describing moved and skipped files.
        """
        from .execution import organize_artifacts
        return organize_artifacts(self, build_dir=build_dir, output_dir=output_dir,
                                  overwrite=overwrite, context=context)


class Part(Component):
    """Lowest-level component class used by device-specific subclasses.

    :ivar prefix: Default reference-designator prefix.
    :ivar params: Parameters formatted by the component's text method.
    :ivar pins: Instance pins keyed by terminal number.
    """
    prefix = 'X'

    def __init__(
        self,
        parent: "Block | None",
        parameters: Any = (),
        refdes: str = "Auto",
    ) -> None:
        """Create a component, assign its pins, and parse its parameters.

        :param parent: The containing block, or ``None`` for an unattached
            component.
        :param parameters: Component values, model names, or other
            constructor parameters.
        :param refdes: The explicit reference designator or ``"Auto"`` for
            automatic numbering.
        :return: None.
        """
        if isinstance(refdes, str) and refdes.casefold() == "auto":
            refdes = "Auto"
        else:
            prefix_str = getattr(self, 'prefix', 'X')
            if not refdes.upper().startswith(prefix_str.upper()):
                refdes = f"{prefix_str}{refdes}"

        if not isinstance(parameters, (tuple, list, dict)):
            parameters = (parameters,)

        self.params = []
        Component.__init__(self, parent, refdes)
        self._clone_pins()
        self.model(parameters)

    def show_parts(self, parent_number=''):
        """Keep the block API compatible; leaf parts emit through their
        parent.

        :param parent_number: Optional hierarchy suffix accepted for API
            compatibility.
        :return: An empty component-line list and an empty model mapping.
        """
        return ([], {})

    def model(self, parameters):
        """Store generic component parameters; subclasses may parse them.

        :param parameters: The values or model parameters supplied to the
            component.
        :return: None.
        """
        if parameters != ():
            self.params = list(parameters)

    def text(self):
        """Return the value and model parameters for a netlist line.

        :return: The formatted component value and parameter text.
        """
        ss = ''
        if (
            len(self.params) == 2
            and isinstance(self.params[0], str)
            and isinstance(self.params[1], (tuple, dict))
            ):
            ss = f"{self.params[0] % self.params[1]}"
        else:
            for s in self.params:
                ss += f"{s} "
        return ss

    def __repr__(self):
        """Return the component reference designator.

        :return: The reference designator, or an empty string if unset.
        """
        return self.refdes or ""


class Part2(Part):
    """Two-terminal component base class with positive and negative pins.

    :ivar p: Positive terminal.
    :ivar m: Negative terminal.
    """

    def __init__(
        self,
        parent: "Block | None",
        parameters: Any = (),
        refdes: str = "Auto",
    ) -> None:
        """Create a two-terminal component exposing pins ``p`` and ``m``.

        :param parent: The containing block, or ``None`` for an unattached
            component.
        :param parameters: Component values or model parameters.
        :param refdes: The explicit reference designator or ``"Auto"`` for
            automatic numbering.
        :return: None.
        """
        self.p = Pin('p', 1)
        self.m = Pin('m', 2)
        Part.__init__(self, parent, parameters, refdes)


def change_value(str_value):
    """Convert an SI-suffixed string such as ``10k`` to a float.

    :param str_value: The value to convert; strings may use an SI prefix.
    :return: A float for a recognized numeric string; otherwise the input
        value, with string inputs normalized to uppercase.
    """
    if isinstance(str_value, str):
        str_value = str_value.upper()
        g = re.match(r'([\d.]+E*[-+\d]*)(MEG|[TGKMUNP]*)', str_value)
        if g:
            value = float(g.group(1))
            si_prefix = g.group(2)
            si_prefix = re.sub(r'MEG', '1E6', si_prefix)
            si_prefix = re.sub(r'T', '1E12', si_prefix)
            si_prefix = re.sub(r'G', '1E9', si_prefix)
            si_prefix = re.sub(r'K', '1E3', si_prefix)
            si_prefix = re.sub(r'M', '1E-3', si_prefix)
            si_prefix = re.sub(r'U', '1E-6', si_prefix)
            si_prefix = re.sub(r'N', '1E-9', si_prefix)
            si_prefix = re.sub(r'P', '1E-12', si_prefix)
            si_prefix = re.sub(r'F', '1E-15', si_prefix)
            if si_prefix == '':
                si_prefix = '1'
            str_value = value * float(si_prefix)
    return str_value


def NC(*pins, r: str | None = None) -> None:
    """Explicitly mark one or multiple pins as No-Connect (NC).

    :param pins: Pins to mark, optionally nested in lists or tuples.
    :param r: Optional resistance value for the generated NC pull-down.
    :return: None.
    :raises TypeError: If any supplied item is neither a pin nor a nested
        list or tuple of pins.
    """
    for item in pins:
        if isinstance(item, (list, tuple)):
            NC(*item, r=r)
        elif hasattr(item, 'is_nc'):
            item.is_nc = True
            if r is not None:
                item.nc_r = str(r)
        else:
            raise TypeError(f"Invalid type for NC declaration: {type(item)}")