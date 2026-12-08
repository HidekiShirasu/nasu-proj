"""tb_lpf_comparison_ng.py: Compare second-order low-pass filter responses.
Compare second-order Butterworth, Chebyshev and Bessel low-pass filters.

All three have unity DC gain and a 1 kHz half-power frequency relative to
that gain. The 0.5 dB Chebyshev type-I response peaks 0.5 dB above its DC
gain; its conventional passband-edge frequency is therefore not 1 kHz.
The E devices model ideal voltage followers.

Plot V(BUTTERWORTH), V(CHEBYSHEV), and V(BESSEL) in the AC and transient
RAW files. The transient input is a 0 to 1 V, 125 Hz square wave.
"""

from nasu.core import Node
from nasu.ngspice import C, R, Ngspice, VCVS, VSRC


class LpfComparison(Ngspice):
    """Three unity-gain Sallen-Key low-pass filters."""

    name = "lpf_comparison"

    def circuit(self):
        source = VSRC(self, "PULSE(0 1 1m 1u 1u 4m 8m) AC 1", "VIN")
        vin = Node(self, (source.p,), "IN")
        gnd = Node(self, (source.m,), "0")

        for output, resistance, feedback_capacitance in (
            ("BUTTERWORTH", 11.2e3, 20e-9),
            ("CHEBYSHEV", 10.8e3, 29.8e-9),
            ("BESSEL", 10.8e3, 13.3e-9),
        ):
            r1 = R(self, resistance)
            r2 = R(self, resistance)
            c1 = C(self, feedback_capacitance)
            c2 = C(self, 10e-9)
            e = VCVS(self, 1)

            Node(self, (vin, r1.p))
            Node(self, (r1.m, r2.p, c1.p))
            Node(self, (r2.m, c2.p, e.inp))
            Node(self, (c1.m, e.p), output)

            Node(self, (gnd, c2.m, e.inm, e.m))


if __name__ == "__main__":
    top = LpfComparison()
    top.ac("DEC", 200, "1", "100k")
    top.tran("2u", "12m")
