"""nasu_demo_parts.py: NASU デモ用パーツ
spice model: NASU_Demo.lib
"""

from nasu.core import Part, Pin
from nasu.spice import SpicePartMixin, Q, D, M


class Nasu_demo_npn(SpicePartMixin, Q):
    value = "nasu_demo_npn"


class Nasu_demo_pnp(SpicePartMixin, Q):
    value = "nasu_demo_pnp"


class Nasu_demo_diode(SpicePartMixin, D):
    value = "nasu_demo_d"


class Nasu_demo_schottky(SpicePartMixin, D):
    value = "nasu_demo_schottky"


class Nasu_demo_varactor(SpicePartMixin, D):
    value = "nasu_demo_varactor"


class Nasu_cmos130_n(SpicePartMixin, M):
    value = "nasu_cmos130_n"


class Nasu_cmos130_p(SpicePartMixin, M):
    value = "nasu_cmos130_p"

