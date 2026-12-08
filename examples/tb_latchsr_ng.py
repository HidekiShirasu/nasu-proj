"""tb_latchsr_ng.py: Testbench for the latch with asynchronous set and reset.
"""
from nasu.core import Block, Node, Pin
from nasu.ngspice import C, M, Ngspice, VSRC

class Nor2(Block):
    """Two-input CMOS NOR gate."""

    a = Pin("A", 1)
    b = Pin("B", 2)
    y = Pin("Y", 3)
    vdd = Pin("VDD", 4)
    vss = Pin("VSS", 5)

    def circuit(self, parameters):
        mp1 = M(self, "cmos130_p W=2u L=0.13u")
        mp2 = M(self, "cmos130_p W=2u L=0.13u")
        mn1 = M(self, "cmos130_n W=1u L=0.13u")
        mn2 = M(self, "cmos130_n W=1u L=0.13u")

        # VDD connections.
        Node(self, (self.vdd, mp1.s, mp1.b, mp2.b))

        # Input connections.
        Node(self, (self.a, mp1.g, mn1.g))
        Node(self, (self.b, mp2.g, mn2.g))

        # Series PMOS pull-up network.
        Node(self, (mp1.d, mp2.s))

        # Parallel NMOS pull-down network.
        Node(self, (self.y, mp2.d, mn1.d, mn2.d))

        # VSS connections.
        Node(self, (self.vss, mn1.s, mn2.s, mn1.b, mn2.b))


class LatchSR(Block):
    """SR latch with active-high set and reset.

    """

    set = Pin("SET", 1)
    reset = Pin("RESET", 2)
    q = Pin("Q", 3)
    qb = Pin("QB", 4)
    vdd = Pin("VDD", 5)
    vss = Pin("VSS", 6)

    def circuit(self, parameters):
        q_nor = Nor2(self)
        qb_nor = Nor2(self)

        # VDD connections.
        Node(self, (self.vdd, q_nor.vdd, qb_nor.vdd))

        # NOR gate cross-coupling connections.
        Node(self, (self.set, qb_nor.a))
        nq = Node(self, (q_nor.y, qb_nor.b))

        Node(self, (self.reset, q_nor.a))
        nqb = Node(self, (qb_nor.y, q_nor.b))

        # Output connections.
        Node(self, (self.q, nq))
        Node(self, (self.qb, nqb))

        # VSS connections.
        Node(self, (self.vss, q_nor.vss, qb_nor.vss))

        # set Initial condition
        nq.ic(1.0)
        nqb.ic(0.0)




class TbLatchSR(Ngspice):
    """Transient testbench for the NOR SR latch."""

    name = "tb_latchsr"

    def circuit(self):
        self.add_model(
            "cmos130_n", "NMOS",
            {"LEVEL": 1, "VTO": 0.45, "KP": "120u",
             "GAMMA": 0.4, "PHI": 0.7, "LAMBDA": 0.05},
        )
        self.add_model(
            "cmos130_p", "PMOS",
            {"LEVEL": 1, "VTO": -0.45, "KP": "50u",
             "GAMMA": 0.4, "PHI": 0.7, "LAMBDA": 0.05},
        )

        supply = VSRC(self, "1.8", "VDD")
        set_source = VSRC(self, "PULSE(0 1.8 10n 0.1n 0.1n 5n 40n)", "VSET")
        reset_source = VSRC(self, "PULSE(0 1.8 25n 0.1n 0.1n 5n 40n)", "VRESET")
        latch = LatchSR(self)
        q_load = C(self, "10f")
        qb_load = C(self, "10f")

        # VDD connection.
        Node(self, (supply.p, latch.vdd), "VDD")

        Node(self, (set_source.p, latch.set), "SET")
        Node(self, (reset_source.p, latch.reset), "RESET")
        Node(self, (latch.q, q_load.p), "Q")
        Node(self, (latch.qb, qb_load.p), "QB")

        # VSS connection.
        gnd = Node(self, (supply.m, set_source.m), "0")
        Node(self, (gnd, reset_source.m, latch.vss))
        Node(self, (gnd, q_load.m, qb_load.m))


if __name__ == "__main__":
    TbLatchSR().tran("0.01n", "40n")

