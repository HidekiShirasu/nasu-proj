"""kicad.py - NASU KiCad Netlist Export Backend
"""

import re
from datetime import datetime
from typing import Any
from nasu.core import Top


class KiCadExporter:
    """
    NASU KiCad Netlist Export Backend.
    Extracts PCB components and generates an S-expression netlist (.net) 
    compatible with KiCad, without modifying the existing core.py.

    :ivar top: Root circuit to export.
    :ivar filename: Destination netlist file.
    :ivar pcb_components: Extracted physical component records.
    :ivar pcb_nets: Resolved net names mapped to reference and pad pairs.
    """
    def __init__(self, top_circuit: Any, filename: str = "output.net") -> None:
        """Extract and write a KiCad netlist for a circuit.

        :param top_circuit: Circuit whose components and resolved nets are exported.
        :param filename: Output file path.
        :return: None.
        """
        self.top = top_circuit
        self.filename = filename
        self.pcb_components: list[dict[str, Any]] = []
        self.pcb_nets: dict[str, set[tuple[str, str]]] = {}

        self._extract_physical_components(self.top)
        self._build_net_connections()
        self._write_netlist()

    def _extract_physical_components(self, block_obj: Any, parent_number: str = "") -> None:
        """Recursively traverse the hierarchy to extract physical components.

        :param block_obj: Block or top-level circuit to traverse.
        :param parent_number: Parent reference suffix used for nested components.
        :return: None.
        """
        for part_key, child in block_obj.parts.items():
            comp_ref = getattr(child, 'refdes', '')
            if not comp_ref or comp_ref == 'Auto':
                comp_ref = str(part_key)

            if parent_number and not comp_ref.endswith(f"_{parent_number}"):
                ref = f"{comp_ref}_{parent_number}"
            else:
                ref = comp_ref

            physical_fp = getattr(child, 'physical', None)
            if isinstance(physical_fp, str) and physical_fp:
                self.pcb_components.append({
                    'ref': ref,
                    'value': getattr(child, 'value', ''),
                    'footprint': physical_fp,
                    'obj': child
                })
            elif hasattr(child, 'parts') and child.parts:
                self._extract_physical_components(child, parent_number=ref)

    def _build_net_connections(self) -> None:
        """Map extracted component pins to resolved net names.

        :return: None.
        """
        for comp in self.pcb_components:
            part_obj = comp['obj']
            ref = comp['ref']

            if not hasattr(part_obj, 'pins') or not isinstance(part_obj.pins, dict):
                continue

            for pin_key, pin_obj in part_obj.pins.items():
                if not hasattr(pin_obj, 'node'):
                    continue

                node_obj = pin_obj.node
                if node_obj:
                    net_name = getattr(node_obj, 'resolved_name', None) or 'OPEN'
                else:
                    net_name = "OPEN"

                pin_map = getattr(part_obj, 'pin_map', None)
                if isinstance(pin_map, dict) and pin_key in pin_map:
                    pad = str(pin_map[pin_key])
                elif isinstance(pin_map, dict) and getattr(pin_obj, 'name', '') in pin_map:
                    pad = str(pin_map[pin_obj.name])
                else:
                    pad = str(getattr(pin_obj, 'number', ''))
                    if not pad or pad == '0':
                        pin_name = getattr(pin_obj, 'name', str(pin_key))
                        digits = re.findall(r'\d+', pin_name)
                        pad = digits[0] if digits else pin_name

                if net_name not in self.pcb_nets:
                    self.pcb_nets[net_name] = set()
                self.pcb_nets[net_name].add((ref, pad))

    def _write_netlist(self) -> None:
        """Write the gathered data in KiCad v6+ S-expression format.

        :return: None.
        """
        lines: list[str] = []
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        lines.append('(export (version "E")')
        lines.append('  (design')
        lines.append('    (source "NASU Generator")')
        lines.append(f'    (date "{timestamp}"))')

        lines.append('  (components')
        for comp in self.pcb_components:
            lines.append(f'    (comp (ref "{comp["ref"]}")')
            lines.append(f'      (value "{comp["value"]}")')
            lines.append(f'      (footprint "{comp["footprint"]}")')

            if getattr(comp['obj'], 'dnp', False) is True:
                lines.append('      (property (name "dnp") (value "1"))')

            lines.append('    )')
        lines.append('  )')

        lines.append('  (nets')
        for idx, (net_name, connections) in enumerate(self.pcb_nets.items(), start=1):
            lines.append(f'    (net (code "{idx}") (name "{net_name}")')
            for ref, pad in sorted(list(connections)):
                lines.append(f'      (node (ref "{ref}") (pin "{pad}"))')
            lines.append('    )')
        lines.append('  )')
        lines.append(')')

        with open(self.filename, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

        print(f"KiCad Netlist successfully exported to {self.filename}")


def export_kicad(self: Top, filename: str = "output.net") -> None:
    """Resolve the circuit and export a KiCad S-expression netlist.

    :param self: Top-level circuit to export.
    :param filename: Destination netlist path.
    :return: None.
    """
    if hasattr(self, 'create_net'):
        self.create_net()
    KiCadExporter(self, filename)


Top.kicad = export_kicad
