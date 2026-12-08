"""tb_active_lpf_ng.py: Compare three second-order Sallen-Key low-pass filters.

The ideal voltage-controlled voltage source (E device) sets the passband gain.
For equal R and C values, f0 = 1 / (2*pi*R*C) and Q = 1 / (3 - gain).
The -3 dB cutoff is relative to the passband gain and differs from f0 when
Q is not 1/sqrt(2).

           f0        Q      gain    -3 dB cutoff
OUT1       1.00 kHz  0.500  1.000   0.644 kHz
OUT2       3.00 kHz  0.707  1.586   3.00 kHz
OUT3      10.01 kHz  1.000  2.000  12.73 kHz

Run from the desired output directory and plot V(OUT1), V(OUT2), and V(OUT3).
"""

from nasu.core import Node
from nasu.ngspice import C, R, Ngspice, VCVS, VSRC


class ActiveLpf(Ngspice):
    """Three Sallen-Key low-pass filters driven by the same AC source."""

    name = "active_lpf"

    def circuit(self):
        source = VSRC(self, "AC 1", "VIN")
        vin = Node(self, (source.p,), "IN")
        gnd = Node(self, (source.m,), "0")

        for i, (resistance, gain) in enumerate(
            (("15.9k", "1"), ("5.3k", "1.586"), ("1.59k", "2")), 1
        ):
            r1 = R(self, resistance)
            r2 = R(self, resistance)
            c1 = C(self, "10n")
            c2 = C(self, "10n")
            e = VCVS(self, gain)

            Node(self, (vin, r1.p))
            Node(self, (r1.m, r2.p, c1.p))
            Node(self, (r2.m, c2.p, e.inp))
            Node(self, (c1.m, e.p), f"OUT{i}")
            Node(self, (c2.m, e.m, e.inm, gnd))


if __name__ == "__main__":
    top = ActiveLpf()
    top.ac("DEC", 200, "1", "1Meg")
