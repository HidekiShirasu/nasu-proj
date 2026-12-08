"""tb_biquad_ng.py: State-variable biquad with LP, BP, and HP outputs.

The ideal E devices act as op-amps. With R = 15.9k and C = 10n, the
natural frequency is about 1 kHz and Q is approximately 1.
Run from the desired output directory and plot V(LP), V(BP), and V(HP).
"""

from nasu.core import Node
from nasu.ngspice import C, R, Ngspice, VCVS, VSRC


class Biquad(Ngspice):
    """Summing amplifier followed by two inverting integrators."""

    name = "biquad"

    def circuit(self):
        source = VSRC(self, "AC 1", "VIN")
        e_hp = VCVS(self, "1Meg")
        e_bp = VCVS(self, "1Meg")
        e_lp = VCVS(self, "1Meg")

        r_in = R(self, "10k")
        r_hp_fb = R(self, "10k")
        r_lp_fb = R(self, "10k")
        r_q = R(self, "20k")
        r_gnd = R(self, "10k")

        r_bp = R(self, "15.9k")
        c_bp = C(self, "10n")

        r_lp = R(self, "15.9k")
        c_lp = C(self, "10n")

        gnd = Node(self, (source.m), "0")

        # 1st stage: summing amplifier.
        Node(self, (source.p, r_in.p), "IN")
        n1 = Node(self, (r_in.m, r_hp_fb.m, e_hp.inm))
        nhp = Node(self, (e_hp.p, r_hp_fb.p), "HP")
        Node(self, (gnd, e_hp.m))

        # 2nd stage: inverting integrator.
        Node(self, (nhp, r_bp.p))
        Node(self, (r_bp.m, c_bp.p, e_bp.inm))
        nbp = Node(self, (e_bp.p, c_bp.m), "BP")
        Node(self, (gnd, e_bp.inp, e_bp.m))

        # 3rd stage: inverting integrator.
        Node(self, (nbp, r_lp.p))
        Node(self, (r_lp.m, c_lp.p, e_lp.inm))
        nlp = Node(self, (e_lp.p, c_lp.m), "LP")
        Node(self, (gnd, e_lp.inp, e_lp.m))

        Node(self, (n1, r_lp_fb.m))
        Node(self, (r_lp_fb.p, nlp))

        Node(self, (r_q.p, nbp))
        Node(self, (r_gnd.p, r_q.m, e_hp.inp))
        Node(self, (gnd, r_gnd.m))



if __name__ == "__main__":
    top = Biquad()
    top.ac("DEC", 200, "10", "100k")
