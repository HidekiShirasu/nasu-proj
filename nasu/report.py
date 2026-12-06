"""report.py: Generate Markdown circuit reports and JSON source maps."""

import json
from copy import deepcopy
from datetime import datetime, timezone
from .core import Block, Node, Part, Pin, __version__

REPORT_VERSION = "0.1"


def _markdown_cell(value):
    """Escape a value for inclusion in a Markdown table cell.

    :param value: Value to convert to text.
    :return: Text with table separators and newlines escaped.
    """
    return str(value).replace("|", r"\|").replace("\n", " ")


def _source_text(source_location):
    """Format source-location metadata for a report.

    :param source_location: Mapping containing file and line, or None.
    :return: Formatted location or ``N/A``.
    """
    if not source_location:
        return "N/A"
    return f"{source_location['file']}:{source_location['line']}"


def _object_name(parent, child, key):
    """Choose a child object's attribute name or reference fallback.

    :param parent: Object containing the child.
    :param child: Component whose name is needed.
    :param key: Fallback key from the parent's component mapping.
    :return: Name used in the report hierarchy.
    """
    for attr_name, value in vars(parent).items():
        if value is child and not attr_name.startswith("_"):
            return attr_name
    return getattr(child, "refdes", None) or str(key)


def _items_with_paths(block, scope="top"):
    """Traverse circuit objects with their hierarchical paths.

    :param block: Starting block.
    :param scope: Path prefix for the starting block.
    :return: Iterator of object and path pairs.
    """
    yield block, scope
    for key, child in block.parts.items():
        name = _object_name(block, child, key)
        child_scope = f"{scope}.{name}"
        if isinstance(child, Block):
            yield from _items_with_paths(child, child_scope)
        else:
            yield child, child_scope


def _declared_nc_pins(top):
    """Yield distinct pins marked as intentionally unconnected.

    :param top: Top-level circuit to inspect.
    :return: Iterator of owning object, path, and pin triples.
    """
    seen = set()
    for item, path in _items_with_paths(top):
        for pin in getattr(item, "pins", {}).values():
            if id(pin) not in seen and getattr(pin, "is_nc", False):
                seen.add(id(pin))
                yield item, path, pin


def generate_report(
    top,
    md_path="circuit_report.md",
    json_path="circuit_map.json",
):
    """Write a Markdown circuit report and JSON source map.

    The normal netlist-generation path is used first so resolved net names
    and automatically assigned open-pin nets match simulator output.

    :param top: Top-level circuit to report.
    :param md_path: Destination Markdown report path.
    :param json_path: Destination JSON circuit map path.
    :return: None.
    """
    nc_pins = list(_declared_nc_pins(top))
    nc_records = [
        {
            "part_path": path,
            "pin_name": pin.name,
            "source_location": getattr(item, "source_location", None),
        }
        for item, path, pin in nc_pins
    ]
    nc_nodes = set()
    nc_net_names = set()
    if nc_pins:
        top._check_nc_connections()
        # Resolve NC dummy nodes on a copy so report generation leaves NC flags intact.
        top = deepcopy(top)
        for item, _, pin in _declared_nc_pins(top):
            name = f"NC_{getattr(item, 'refdes', None) or 'TOP'}_{pin.name}"
            if name in top.nodes:
                node = top.nodes[name]
                if node is not pin._nc_dummy_node:
                    raise ValueError(f"NC dummy node {name!r} already exists")
            else:
                node = Node(top, (), name=name)
                node.resolved_name = name
            pin.node = node
            pin.is_nc = False
            nc_nodes.add(id(node))
            nc_net_names.add(name)

    top.show_parts()

    object_paths = {id(top): "top"}
    hierarchy_records = []
    all_blocks = []

    def index_object_paths(block, scope):
        """Index descendant objects by their hierarchical paths.

        :param block: Block whose children are indexed.
        :param scope: Hierarchical path of the block.
        :return: None.
        """
        for key, child in block.parts.items():
            child_scope = f"{scope}.{_object_name(block, child, key)}"
            object_paths[id(child)] = child_scope
            if isinstance(child, Block) and not isinstance(child, Part):
                index_object_paths(child, child_scope)

    index_object_paths(top, "top")

    def pin_path(pin):
        """Build a hierarchical path for a pin.

        :param pin: Pin whose owner and name form the path.
        :return: Hierarchical pin path.
        """
        owner_path = object_paths.get(
            id(pin.part), getattr(pin.part, "refdes", None) or "unknown"
        )
        return f"{owner_path}.{pin.name}"

    def visit(block, scope):
        """Collect component and net information for a block hierarchy.

        :param block: Block to visit.
        :param scope: Hierarchical path of the block.
        :return: None.
        """
        all_blocks.append((block, scope))
        child_blocks = []
        parts = []
        pin_connections = []

        for key, child in block.parts.items():
            child_scope = f"{scope}.{_object_name(block, child, key)}"
            if isinstance(child, Part):
                parts.append(
                    {
                        "name": child_scope.rsplit(".", 1)[-1],
                        "part_path": child_scope,
                        "type": type(child).__name__,
                        "value": str(child.text()).strip(),
                        "spice_ref": child.refdes,
                        "source_location": getattr(
                            child, "source_location", None
                        ),
                    }
                )
                for pin in child.pins.values():
                    node = pin.node
                    pin_connections.append(
                        {
                            "part_path": child_scope,
                            "pin_name": pin.name,
                            "spice_net": (
                                getattr(node, "resolved_name", "")
                                if node is not None
                                else ""
                            ),
                            "local_node_name": (
                                getattr(node, "name", "")
                                if node is not None
                                else ""
                            ),
                            "source_location": getattr(
                                child, "source_location", None
                            ),
                        }
                    )
            elif isinstance(child, Block):
                child_blocks.append((child, child_scope))

        nodes = []
        for node in block.nodes.values():
            spice_net = node.resolved_name or node.name
            pins = sorted(
                {
                    pin_path(pin)
                    for pin in node.pin_list
                    if isinstance(pin, Pin)
                }
            )
            is_boundary = any(
                isinstance(pin.part, Block)
                and not isinstance(pin.part, Part)
                and pin in getattr(pin.part, "pins", {}).values()
                for pin in node.pin_list
                if isinstance(pin, Pin)
            )
            if spice_net == "0":
                scope_type = "Global/GND"
            elif block is top:
                scope_type = "Global/External"
            elif is_boundary:
                scope_type = "External Boundary"
            else:
                scope_type = "Internal Local"
            nodes.append(
                {
                    "local_node_name": node.name,
                    "spice_net": spice_net,
                    "scope_type": scope_type,
                    "pins": pins,
                    "source_location": getattr(
                        node, "source_location", None
                    ),
                    "source_locations": getattr(
                        node, "source_locations", []
                    ),
                    "creation_type": _node_creation_type(node),
                }
            )

        hierarchy_records.append(
            {
                "scope": scope,
                "class_name": type(block).__name__,
                "parts": parts,
                "nets": nodes,
                "pin_connections": pin_connections,
            }
        )
        for child, child_scope in child_blocks:
            visit(child, child_scope)

    visit(top, "top")

    dot_commands = []
    for block, scope in all_blocks:
        if block is top:
            for index, statement in enumerate(top.simulation):
                dot_commands.append(
                    {
                        "type": _command_type(statement),
                        "statement": str(statement),
                        "scope": type(top).__name__,
                        "source_location": (
                            getattr(top, "_simulation_sources", [])[index]
                            if index
                            < len(getattr(top, "_simulation_sources", []))
                            else None
                        ),
                    }
                )
            for attribute, directive in (
                ("library", ".lib"),
                ("include", ".inc"),
            ):
                configured = getattr(top, attribute, ())
                values = (
                    [configured]
                    if isinstance(configured, str)
                    else configured
                )
                for value in values:
                    dot_commands.append(
                        {
                            "type": directive,
                            "statement": f"{directive} {value}",
                            "scope": type(top).__name__,
                            "source_location": None,
                        }
                    )
        for model in getattr(block, "models", ()):
            statement = _model_statement(model)
            dot_commands.append(
                {
                    "type": ".model",
                    "statement": statement,
                    "scope": scope,
                    "source_location": getattr(
                        model, "source_location", None
                    ),
                }
            )

    global_nets_by_name = {}
    for hierarchy in hierarchy_records:
        for node in hierarchy["nets"]:
            spice_net = node["spice_net"]
            entry = global_nets_by_name.setdefault(
                spice_net,
                {
                    "spice_net": spice_net,
                    "node_name": node["local_node_name"],
                    "is_open": spice_net.startswith("OPEN"),
                    "defining_scope": hierarchy["scope"],
                    "creation_type": node["creation_type"],
                    "source_location": node["source_location"],
                    "pins": [],
                    "waveform_signal": (
                        None if spice_net == "0" else f"v({spice_net})"
                    ),
                },
            )
            entry["pins"].extend(
                {
                    "part_path": pin.rsplit(".", 1)[0],
                    "pin_name": pin.rsplit(".", 1)[-1],
                }
                for pin in node["pins"]
            )
    global_nets = []
    for entry in global_nets_by_name.values():
        entry["pins"] = sorted(
            entry["pins"],
            key=lambda pin: (pin["part_path"], pin["pin_name"]),
        )
        entry["pins"] = [
            pin
            for index, pin in enumerate(entry["pins"])
            if index == 0 or pin != entry["pins"][index - 1]
        ]
        global_nets.append(entry)
    global_nets.sort(key=lambda entry: entry["spice_net"])

    source_files = set()
    for hierarchy in hierarchy_records:
        for part in hierarchy["parts"]:
            location = part["source_location"]
            if location:
                source_files.add(location["file"])
        for node in hierarchy["nets"]:
            for location in node.get("source_locations", []) or []:
                if location:
                    source_files.add(location["file"])
    for command in dot_commands:
        location = command["source_location"]
        if location:
            source_files.add(location["file"])

    generated_at = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")
    circuit_map = {
        "version": REPORT_VERSION,
        "generator_version": __version__,
        "top_circuit": type(top).__name__,
        "generated_at": generated_at,
        "source_files": sorted(source_files),
        "dot_commands": dot_commands,
        "hierarchies": hierarchy_records,
        "global_nets": global_nets,
    }
    net_count = len({
        node.resolved_name or node.name
        for block, _ in all_blocks
        for node in block.nodes.values()
        if id(node) not in nc_nodes
        and _node_creation_type(node) != "Open Pin Fallback"
    })
    _write_markdown_report(
        md_path, circuit_map, nc_records, nc_net_names, net_count
    )
    with open(json_path, "w", encoding="utf-8") as json_file:
        json.dump(circuit_map, json_file, ensure_ascii=False, indent=2)
        json_file.write("\n")

def _node_creation_type(node):
    """Classify a node by its resolved or declared name.

    :param node: Node to classify.
    :return: Human-readable node creation category.
    """
    if node.name == "0" or node.resolved_name == "0":
        return "System GND Node"
    if node.name == "OPEN" or node.name.startswith("OPEN_"):
        return "Open Pin Fallback"
    if node.name.startswith("NC_"):
        return "No-Connect Fallback"
    if node.name.startswith("n") and node.name[1:3].isdigit():
        return "Auto node()"
    return "Explicit node()"

def _command_type(statement):
    """Extract the first command token from a simulation statement.

    :param statement: Simulation statement.
    :return: Lowercase command token, or an empty string.
    """
    command = str(statement).strip().split(maxsplit=1)
    return command[0].lower() if command else ""

def _model_statement(model):
    """Format a device model as a SPICE model statement.

    :param model: Model carrying a name, type, and parameter mapping.
    :return: SPICE model statement.
    """
    parameters = " ".join(
        f"{key}={value}" for key, value in model.parameters.items()
    )
    suffix = f" ({parameters})" if parameters else ""
    return f".model {model.name} {model.model_type}{suffix}"

def _write_markdown_report(
    md_path, circuit_map, nc_records, nc_net_names, net_count
):
    """Render a circuit map as a Markdown report.

    :param md_path: Destination Markdown path.
    :param circuit_map: Structured circuit information.
    :param nc_records: Declared NC pin records.
    :param nc_net_names: Synthetic NC net names to omit from normal net lists.
    :param net_count: Number of reported nets.
    :return: None.
    """
    generated_at = datetime.fromisoformat(
        circuit_map["generated_at"].replace("Z", "+00:00")
    ).strftime("%Y-%m-%d %H:%M:%S UTC")
    has_open_nets = any(
        net["is_open"] for net in circuit_map["global_nets"]
    )
    status = "WARNING: Open Pins Detected" if has_open_nets else "VALID"
    lines = [
        "# NASU Circuit Mapping Report",
        "",
        f"* **Top Circuit:** `{circuit_map['top_circuit']}`",
        f"* **Generated:** `{generated_at}`",
        f"* **Status:** `{status}`",
        f"* **Part Count:** `{sum(len(h['parts']) for h in circuit_map['hierarchies'])}`",
        f"* **Net Count:** `{net_count}`",
        "",
        "---",
        "",
        "## 1. Nets Breakdown per Hierarchy",
        "",
    ]

    def source_locations(node):
        """Format and deduplicate a node record's source locations.

        :param node: Node record containing source metadata.
        :return: Ordered list of formatted source locations.
        """
        locations = node["source_locations"] or [node["source_location"]]
        return list(dict.fromkeys(_source_text(location) for location in locations))

    net_sources = {}
    for hierarchy in circuit_map["hierarchies"]:
        pins_by_net = {}
        for node in hierarchy["nets"]:
            if node["spice_net"] in nc_net_names:
                continue
            pins_by_net.setdefault(node["spice_net"], set()).update(node["pins"])
            net_sources.setdefault(node["spice_net"], set()).update(
                source_locations(node)
            )
        lines.extend(
            [
                f"### Scope: `{hierarchy['scope']}` "
                f"({hierarchy['class_name']})",
                "",
                "| Source Line | SPICE Net | Connected Member Pins | Scope Type |",
                "| :--- | :--- | :--- | :--- |",
            ]
        )
        for node in hierarchy["nets"]:
            if node["spice_net"] in nc_net_names:
                continue
            for location in source_locations(node):
                pins = ", ".join(sorted(pins_by_net[node["spice_net"]]))
                lines.append(
                    f"| `{_markdown_cell(location)}` "
                    f"| `{_markdown_cell(node['spice_net'])}` "
                    f"| `{_markdown_cell(pins)}` "
                    f"| {_markdown_cell(node['scope_type'])} |"
                )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. SPICE Net Source Origin Table",
            "",
            "| SPICE Net | Defining Scope | Source File & Line | Creation Type |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )
    for hierarchy in circuit_map["hierarchies"]:
        for node in hierarchy["nets"]:
            if node["spice_net"] in nc_net_names:
                continue
            for location in source_locations(node):
                lines.append(
                    f"| `{_markdown_cell(node['spice_net'])}` "
                    f"| `{_markdown_cell(hierarchy['scope'])}` "
                    f"| `{_markdown_cell(location)}` "
                    f"| {_markdown_cell(node['creation_type'])} |"
                )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. SPICE Net to Object Mapping (Global Overview)",
            "",
            "| SPICE Net | Connected Pins | Source Line |",
            "| :--- | :--- | :--- |",
        ]
    )
    for net in circuit_map["global_nets"]:
        if net["spice_net"] in nc_net_names:
            continue
        connected_pins = ", ".join(
            "{}.{}".format(pin["part_path"], pin["pin_name"])
            for pin in net["pins"]
        )
        lines.append(
            f"| `{_markdown_cell(net['spice_net'])}` "
            f"| `{_markdown_cell(connected_pins)}` "
            f"| `{_markdown_cell(', '.join(sorted(net_sources.get(net['spice_net'], {'N/A'}))))}` |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 4. Part Pin Connection Details",
            "",
            "| Part Path | Pin Name | SPICE Net | Source Line |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )
    for hierarchy in circuit_map["hierarchies"]:
        for pin in hierarchy["pin_connections"]:
            spice_net = "NC" if pin["spice_net"] in nc_net_names else pin["spice_net"]
            lines.append(
                f"| `{_markdown_cell(pin['part_path'])}` "
                f"| `{_markdown_cell(pin['pin_name'])}` "
                f"| `{_markdown_cell(spice_net)}` "
                f"| `{_markdown_cell(_source_text(pin['source_location']))}` |"
            )
    lines.extend([
        "", "---", "", "## 5. No-Connect Pins", "",
        "| Part Path | Pin Name | Source Line |",
        "| :--- | :--- | :--- |",
    ])
    for pin in nc_records:
        lines.append(
            f"| `{_markdown_cell(pin['part_path'])}` "
            f"| `{_markdown_cell(pin['pin_name'])}` "
            f"| `{_markdown_cell(_source_text(pin['source_location']))}` |"
        )
    if not nc_records:
        lines.extend(["", "No NC pins."])

    lines.extend([
        "", "---", "", "## 6. SPICE Dot Commands Summary", "",
        "| Index | Command Type | SPICE Statement | Source Scope / Origin | Source Line |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ])
    for index, command in enumerate(circuit_map["dot_commands"], 1):
        lines.append(
            f"| {index} | `{_markdown_cell(command['type'])}` "
            f"| `{_markdown_cell(command['statement'])}` "
            f"| `{_markdown_cell(command['scope'])}` "
            f"| `{_markdown_cell(_source_text(command['source_location']))}` |"
        )

    lines.extend(["", "---", "", "## 7. Parts Breakdown per Hierarchy", ""])
    for hierarchy in circuit_map["hierarchies"]:
        lines.extend([
            f"### Scope: `{hierarchy['scope']}` ({hierarchy['class_name']})",
            "",
            "| Source Line | SPICE Reference | Type | Value / Model |",
            "| :--- | :--- | :--- | :--- |",
        ])
        for part in hierarchy["parts"]:
            lines.append(
                f"| `{_markdown_cell(_source_text(part['source_location']))}` "
                f"| `{_markdown_cell(part['spice_ref'])}` "
                f"| `{_markdown_cell(part['type'])}` "
                f"| `{_markdown_cell(part['value'])}` |"
            )

    lines.extend([
        "", "---", "", "## 8. Hierarchy Summary", "", "```text",
        f"{circuit_map['top_circuit']} (Top)",
    ])
    hierarchies_by_scope = {
        hierarchy["scope"]: hierarchy for hierarchy in circuit_map["hierarchies"]
    }

    def append_hierarchy(scope, depth):
        """Append the parts and children of a hierarchy to the report.

        :param scope: Hierarchy path to render.
        :param depth: Indentation depth.
        :return: None.
        """
        hierarchy = hierarchies_by_scope[scope]
        for part in hierarchy["parts"]:
            lines.append(
                f"{' │  ' * depth} ├── {part['name']} (Part: {part['type']})"
            )
        for child_scope, child in hierarchies_by_scope.items():
            if (child_scope.startswith(scope + ".")
                    and child_scope.count(".") == scope.count(".") + 1):
                lines.append(
                    f"{' │  ' * depth} ├── {child_scope.rsplit('.', 1)[-1]} "
                    f"(Block: {child['class_name']})"
                )
                append_hierarchy(child_scope, depth + 1)

    append_hierarchy("top", 1)
    lines.append("```")
    with open(md_path, "w", encoding="utf-8") as markdown_file:
        markdown_file.write("\n".join(lines) + "\n")
