"""tb_attenuator_ng.py: Compare 50-ohm, 10 dB pi and T attenuators.

Run from the desired output directory. In the generated RAW file, compare
V(PI_OUT)/V(PI_IN) and V(T_OUT)/V(T_IN): both are approximately 0.316
in magnitude, or -10 dB.
"""

from nasu.core import Node
from nasu.ngspice import R, Ngspice, VSRC


class Attenuator(Ngspice):
    """Pi and T attenuators with matched 50-ohm source and load."""

    name = "attenuator"

    def circuit(self):
        source = VSRC(self, "AC 1", "VIN")
        vin = Node(self, (source.p,), "IN")
        gnd = Node(self, (source.m,), "0")

        # Pi attenuator
        rs = R(self, 50.0)
        r1 = R(self, 96.2475)
        r2 = R(self, 71.1512)
        r3 = R(self, 96.2475)
        rl = R(self, 50.0)
        Node(self, (vin, rs.p))
        Node(self, (rs.m, r1.p, r2.p), "PI_IN")
        Node(self, (r2.m, r3.p, rl.p), "PI_OUT")
        Node(self, (gnd, r1.m, r3.m, rl.m))

        # T attenuator
        rs = R(self, 50.0)
        r1 = R(self, 25.9747)
        r2 = R(self, 25.9747)
        r3 = R(self, 35.1364)
        rl = R(self, 50.0)
        Node(self, (vin, rs.p))
        Node(self, (rs.m, r1.p), "T_IN")
        Node(self, (r1.m, r2.p, r3.p))
        Node(self, (r2.m, rl.p), "T_OUT")
        Node(self, (gnd, r3.m, rl.m))


if __name__ == "__main__":
    top = Attenuator()
    top.ac("DEC", 10, "1k", "10Meg")
