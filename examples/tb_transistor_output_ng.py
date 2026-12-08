"""tb_transistor_output_ng.py: NPN output characteristics: sweep VCE for several
fixed VBE values.

The demonstration model is swept over VCE = 0 to 10 V in 0.1 V increments
and VBE = 0.55 to 0.75 V in 0.05 V increments.

"""

from nasu.core import Node
from nasu.ngspice import Ngspice, VSRC
from nasu_demo_parts import Nasu_demo_npn

class TransistorOutput(Ngspice):
    """NPN output characteristics using ngspice."""

    name = "transistor_output_ngspice"
    include = ["NASU_Demo.lib"]

    def circuit(self):
        tr = Nasu_demo_npn(self)
        vce = VSRC(self, "DC 0", "VCE")
        vbe = VSRC(self, "DC 0", "VBE")

        Node(self, (tr.c, vce.p), "C")
        Node(self, (tr.b, vbe.p), "B")
        Node(self, (tr.e, vce.m, vbe.m), "0")


if __name__ == "__main__":
    top = TransistorOutput()
    top.dc_str("VCE 0 10 0.1 VBE 0.55 0.75 0.05")
