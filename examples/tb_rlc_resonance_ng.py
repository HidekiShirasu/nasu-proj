"""tb_rlc_resonance_ng.py: Compare three series RLC resonances.

OUT1: 5.03 kHz, Q = 31.6; OUT2: 15.9 kHz, Q = 10; OUT3: 1.59 kHz, Q = 2.
Run from the desired output directory and plot V(OUT1), V(OUT2), and V(OUT3).
"""

from nasu.core import Node
from nasu.ngspice import C, L, R, Ngspice, VSRC


class RlcResonance(Ngspice):
    """Three series RLC circuits with outputs measured across their resistors."""

    name = "rlc_resonance"

    def circuit(self):
        source = VSRC(self, "AC 1", "VIN")
        nin = Node(self, (source.p,))
        gnd = Node(self, (source.m,), "0")

        # OUT1: 5.03 kHz, Q = 31.6
        l = L(self, "10m", "L1")
        c = C(self, "100n", "C1")
        r = R(self, "10", "R1")
  
        Node(self, (nin, l.p))
        Node(self, (l.m, c.p))
        Node(self, (c.m, r.p), "OUT1")
        Node(self, (r.m, gnd))

        # OUT2: 15.9 kHz, Q = 10
        l = L(self, "10m", "L2")
        c = C(self, "10n", "C2")
        r = R(self, "100", "R2")

        Node(self, (nin, l.p))
        Node(self, (l.m, c.p))
        Node(self, (c.m, r.p), "OUT2")
        Node(self, (r.m, gnd))

        # OUT3: 1.59 kHz, Q = 2
        l = L(self, "10m", "L3")
        c = C(self, "1u", "C3")
        r = R(self, "50", "R3")

        Node(self, (nin, l.p))
        Node(self, (l.m, c.p))
        Node(self, (c.m, r.p), "OUT3")
        Node(self, (r.m, gnd))



if __name__ == "__main__":
    top = RlcResonance()
    top.ac("DEC", 200, "100", "100k")
