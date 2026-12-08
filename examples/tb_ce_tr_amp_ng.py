"""tb_ce_tr_amp_ng.py: NASU エミッタ接地トランジスタ増幅器 サンプルファイル
"""

from nasu.core import Block, Pin, Node
from nasu.ngspice import Ngspice, VSRC, R, C

from nasu_demo_parts import Nasu_demo_npn

class CommonEmitter(Block):
    """NASU エミッタ接地増幅器"""
    p_in = Pin("IN", 1)
    p_out = Pin("OUT", 2)
    p_gnd = Pin("GND", 3)
    p_pow = Pin("POW", 4)

    def circuit(self, parameters):
        # デバイス定義
        q = Nasu_demo_npn(self)
        # 入力カップリングコンデンサ 0.1μF
        # カットオフ周波数は約 1 / (2π × 0.1μF × (62kΩ//10kΩ)) ≈ 191Hz
        c_in = C(self, "0.1u")
        # ベースバイアス回路 12V * (10k / (62k + 10k)) = 約1.67V
        r_bias_up = R(self, "62k")
        r_bias_dn = R(self, "10k")
        # エミッタ電流 約(1.67V - 0.7V) / 220Ω = 約4.4mA
        r_emitter = R(self, "220")
        # 増幅率は約 -R_C / R_E = -1.5kΩ / 220Ω ≈ -6.8
        r_collector = R(self, "1.5k")
        # 出力カップリングコンデンサ 0.1μF
        # カットオフ周波数は約 1 / (2π × 0.1μF × 1.5kΩ) ≈ 1.06kHz
        c_out = C(self, "0.1u")

        # 電源接続
        Node(self, (self.p_pow, r_bias_up.p, r_collector.p))
        Node(self, (self.p_gnd, r_bias_dn.m, r_emitter.m))

        # 入力接続
        Node(self, (self.p_in, c_in.p))

        # 信号線接続
        bias = Node(self, (r_bias_up.m, r_bias_dn.p))
        Node(self, (c_in.m, bias, q.b))
        Node(self, (q.e, r_emitter.p))
        Node(self, (q.c, r_collector.m, c_out.p))

        # 出力接続
        Node(self, (c_out.m, self.p_out))

class TbCommonEmitter(Ngspice):
    """Ngspice testbench for the common-emitter amplifier."""

    name = "tb_common_emitter"
    include = ["NASU_Demo.lib"]

    def circuit(self):
        amplifier = CommonEmitter(self)
        v_in = VSRC(self, "DC=0 AC=1")
        v_pow = VSRC(self, "12V")
        r_load = R(self, "100k")

        Node(self, (v_in.p, amplifier.p_in), "IN")
        Node(self, (amplifier.p_out, r_load.p), "OUT")

        Node(self, (v_pow.p, amplifier.p_pow))
        Node(self, (v_in.m, v_pow.m, amplifier.p_gnd, r_load.m), "0")


if __name__ == "__main__":
    top = TbCommonEmitter()
    result = top.ac("DEC", 100, "1", "100Meg")


