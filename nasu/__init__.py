"""NASU netlist-generation package.

The package provides the core circuit object model, simulator backends,
realistic passive-component helpers, and KiCad netlist export.
"""

from importlib import import_module as _import_module

from . import core, kicad, ltspice_b_sources, real_rc, report

__all__ = [
    'core',
    'ngspice',
    'ltspice',
    'real_rc',
    'kicad',
    'doctor',
    'report',
    'ltspice_b_sources',
]


def __getattr__(name: str):
    # The backends import doctor indirectly; keep it unloaded for python -m.
    if name in ('doctor', 'ltspice', 'ngspice'):
        return _import_module(f'.{name}', __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))
