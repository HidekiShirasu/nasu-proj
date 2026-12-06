"""
ltspice_b_sources.py
LTspice Behavioral Source Primitives for NASU Framework.

This module provides object-oriented classes for LTspice B-sources
(Arbitrary Behavioral Voltage, Current, Resistance, and Power Sources).
"""

from nasu.core import Part, Pin


class BV(Part):
    """Behavioral Voltage Source (Symbol Name: BV).
    """

    prefix = "B"

    def __init__(self, parent, parameters=(), refdes="Auto"):
        """Create a behavioral voltage source.
        """
        self.p = Pin("p", 1)  # Positive node (n001)
        self.m = Pin("m", 2)  # Negative node (n002)
        self.expr_format = ""
        self.ref_params = []
        self.opts = {}
        super().__init__(parent, parameters, refdes)

    def model(self, parameters):
        """Parse parameters.
        """
        if len(parameters) >= 1:
            self.expr_format = parameters[0]
        if len(parameters) >= 2 and parameters[1] is not None:
            self.ref_params = (
                list(parameters[1])
                if isinstance(parameters[1], (list, tuple))
                else [parameters[1]]
            )
        if len(parameters) >= 3 and isinstance(parameters[2], dict):
            self.opts = parameters[2]

    def text(self):
        """Format the netlist string for the voltage source."""
        expr = (
            self.expr_format.format(*self.ref_params)
            if self.ref_params
            else self.expr_format
        )
        opt_str = " ".join([f"{k}={v}" for k, v in self.opts.items()])
        return f"V={expr} {opt_str}".strip()


class BI(Part):
    """Behavioral Current Source (Symbol Name: BI).
    """

    prefix = "B"

    def __init__(self, parent, parameters=(), refdes="Auto"):
        """Create a behavioral current source.
        """
        self.p = Pin("p", 1)  # Current output node (+)
        self.m = Pin("m", 2)  # Current input node (-)
        self.expr_format = ""
        self.ref_params = []
        self.opts = {}
        super().__init__(parent, parameters, refdes)

    def model(self, parameters):
        """Parse parameters.
        """
        if len(parameters) >= 1:
            self.expr_format = parameters[0]
        if len(parameters) >= 2 and parameters[1] is not None:
            self.ref_params = (
                list(parameters[1])
                if isinstance(parameters[1], (list, tuple))
                else [parameters[1]]
            )
        if len(parameters) >= 3 and isinstance(parameters[2], dict):
            self.opts = parameters[2]

    def text(self):
        """Format the netlist string for the current source.
        """
        expr = (
            self.expr_format.format(*self.ref_params)
            if self.ref_params
            else self.expr_format
        )
        opt_str = " ".join([f"{k}={v}" for k, v in self.opts.items()])
        return f"I={expr} {opt_str}".strip()


class BR(Part):
    """Behavioral Resistor.
    """

    prefix = "B"

    def __init__(self, parent, parameters=(), refdes="Auto"):
        """Create a behavioral resistor.
        """
        self.p = Pin("p", 1)  # Terminal 1
        self.m = Pin("m", 2)  # Terminal 2
        self.expr_format = ""
        self.ref_params = []
        self.opts = {}
        super().__init__(parent, parameters, refdes)

    def model(self, parameters):
        """Parse parameters.
        """
        if len(parameters) >= 1:
            self.expr_format = parameters[0]
        if len(parameters) >= 2 and parameters[1] is not None:
            self.ref_params = (
                list(parameters[1])
                if isinstance(parameters[1], (list, tuple))
                else [parameters[1]]
            )
        if len(parameters) >= 3 and isinstance(parameters[2], dict):
            self.opts = parameters[2]

    def text(self):
        """Format the netlist string for the behavioral resistor.
        """
        expr = (
            self.expr_format.format(*self.ref_params)
            if self.ref_params
            else self.expr_format
        )
        opt_str = " ".join([f"{k}={v}" for k, v in self.opts.items()])
        return f"R={expr} {opt_str}".strip()


class BP(Part):
    """Behavioral Power Source.
    """

    prefix = "B"

    def __init__(self, parent, parameters=(), refdes="Auto"):
        """Create a behavioral power source.
        """
        self.p = Pin("p", 1)  # Terminal 1 (+)
        self.m = Pin("m", 2)  # Terminal 2 (-)
        self.expr_format = ""
        self.ref_params = []
        self.opts = {}
        super().__init__(parent, parameters, refdes)

    def model(self, parameters):
        """Parse parameters.
        """
        if len(parameters) >= 1:
            self.expr_format = parameters[0]
        if len(parameters) >= 2 and parameters[1] is not None:
            self.ref_params = (
                list(parameters[1])
                if isinstance(parameters[1], (list, tuple))
                else [parameters[1]]
            )
        if len(parameters) >= 3 and isinstance(parameters[2], dict):
            self.opts = parameters[2]

    def text(self):
        """Format the netlist string for the power source.
        """
        expr = (
            self.expr_format.format(*self.ref_params)
            if self.ref_params
            else self.expr_format
        )
        opt_str = " ".join([f"{k}={v}" for k, v in self.opts.items()])
        return f"P={expr} {opt_str}".strip()