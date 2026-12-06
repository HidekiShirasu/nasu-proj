# NASU v0.1 回路記述スタイルガイド

本書は、Pythonを用いたSPICEネットリスト自動生成フレームワーク「**NASU (v0.1)**」に
おけるコードの可読性・保守性・再利用性を高めるための公式コーディングスタイルガイドライ
ンです。チーム内や複数プロジェクト間での記述表記のばらつきを防止することを目的とします。
また、他者が回路の理解しやすくするだけでなく、ガイドラインに従い回路記述することで、
生成AIにとっても回路を理解しやすくなり、生成AIによる回路図チェックや、回路図生成、
レイアウト生成も正確にできるようになります。

## 1. 目的と基本原則

1. **回路図思考の維持**
   NASUは単なるプログラムコードではなく、回路図を描くプロセス（デバイス選定 → 電源
   配置 → 素子配置 → 共通配線 → 信号配線接続）を可視化するための言語です。コード構
   造も回路のトポロジーに合わせることを推奨します。

2. **直感性と可読性の優先**
   過度なコードの短縮化や1行への詰め込みを避け、他の設計者が一目で接続関係や信号の
   流れ、各ノードの機能的役割を理解できるように記述します。

3. **機能単位での構造化と適切な階層化**
   複雑な配線は機能ごとに分割して意味のある変数名を与え、コード自体が回路の意図を
   説明するように記述します。また、シミュレーション観測用信号やグランド（`'0'`）は
   階層設計ルールに従って適切に扱います。

4. **実体の回路は複雑なPython構文を避ける**
   NASUの回路記述構文はシンプルなため、Pythonのプログラミング経験が豊富ですと、かなり
   複雑な回路でもPythonの構文を駆使することで記述することができます。ただ、その場合
   回路図ベースの回路設計者から見ると、可読性・保守性が悪化します。そのため、実態の
   回路はできる限り、シンプルなPython構文を使って記述することを推奨します。逆に
   実際の回路を作らないテストベンチやシミュレーション結果の解析は、Python構文やライ
   ブラリをフル活用し、様々な条件で回路検証することを推奨します。


## 2. 命名規約 (Naming Conventions)

Pythonの一般的な標準スタイル (PEP 8) をベースにしつつ、回路素子・電気節点独自の命名規約を設定します。

### 2.1 クラス名

* **Block / Part / Top 派生クラス**: パスカルケース (`PascalCase`) を使用します。

  * 良い例: `TbTAttenuator3dB`, `Lpf5thOdr`, `CustomOpAmp`

  * 悪い例: `tb_t_attenuator`, `lpf5thodr`

### 2.2 変数名・インスタンス名

* **素子インスタンス (`Part`, `Block`)**: 小文字のスネークケース (`snake_case`) またはSPICE素子名に準拠した英数表記（小文字推奨）とします。

  * 良い例: `r_left`, `r_middle`, `c_in`, `amp1`, `vin`

  * 悪い例: `R_Left_1`, `C-IN`, `Temp_Object`

* **節点インスタンス (`Node`) の変数名とネット名**:
  * **Python変数名**: 回路上の機能・役割が明確に伝わる小文字のスネークケース (`snake_case`) を使用します（例: `q1_bias`, `vdd`, `int_node`）。`Part`や`Block`と区別しやすいように接頭辞に`n`や`n_`を入れることを推奨します。
  * **SPICEネット名（`Node` 第3引数）**: 大文字のスネークケース (`SNAKE_CASE`) または明確な信号名表記を推奨します（例: `'VIN'`, `'VOUT'`, `'VDD'`, `'VSS'`, `'CLK_10M'`）。
  * **絶対グランド**: **Top階層にて `Node(self, ..., '0')` として指定（文字列のゼロ）**

### 2.3 端子・ピン (`Pin`) の属性名

* `Pin` インスタンスは小文字のスネークケースまたは極性・機能表記 (`p`, `m`, `inp`, `inm`, `pout`, `gnd`, `vcc`) を標準とします。

`out`は他のPythonのコードで競合する可能性があるため、なるべく避けて、`pout`などを使ってください。

| 対象 | スタイル | 例 | 
| ----- | ----- | ----- | 
| **Class** | PascalCase | `ActiveFilterBlock`, `TbOpampTest` | 
| **Part / Block 変数** | snake_case | `r_feedback`, `c1`, `v_in` | 
| **Node 変数名** | snake_case | `n_q1_bias`, `n_vdd`, `n_att_left` | 
| **Pin 属性** | snake_case / 短縮記号 | `p`, `m`, `inp`, `inm`, `pout`, `gnd` | 
| **SPICEネット名 (`Node` 引数)** | UPPER_CASE | `'IN'`, `'OUT'`, `'V_SENSE'`, `'0'` | 

## 3. 回路記述スタイル (Circuit Description Style)

### 3.1 `circuit()` メソッド内の記述順序ルール（推奨7ステップ）

`Block` および `Top` クラスの `circuit()` メソッド内は、回路構造の明確化と記述のばらつき防止のため、以下の**7つのセクション順**にで記述すると理解しやすくなります。

1. **デバイスモデル定義** (`self.add_model()` などによるモデルパラメータ定義)

2. **電源 部品定義** (`VSRC`, `ISRC` などの独立電源・動作電源定義)

3. **機能部品定義** (`R`, `C`, `L`, `Block` などの一般回路素子定義)

4. **共通ノード変数化宣言** (`vdd`, `vss` などの複数箇所で参照するノード定義)

5. **電源ノード宣言・接続** (各部品の電源ピン・グランドピンの接続)

6. **機能回路ノード接続** (信号経路や中間ノードの接続)

7. **シミュレーション用パラメータ追加設定** (Node.ic等の実行前宣言)

> **注意**: `.tran()`, `.ac()`, `.dc_lin()` などの**シミュレーション解析実行コマンド**は `circuit()` 内には記述できません。必ず Top クラスのコンストラクタ実行（インスタンス化）後に呼び出してください。

#### 基本構造コード例

```python
class TbAmplifier(Block):
    """アンプ回路のブロック記述例"""
    def circuit(self, parameters=()):
        # --------------------------------------------------
        # 1. デバイスモデル定義
        # --------------------------------------------------
        self.add_model('NPN_STD', 'NPN', {'BF': 100, 'VAF': 50})

        # --------------------------------------------------
        # 2. 電源 部品定義
        # --------------------------------------------------
        vin  = VSRC(self, 'SIN(0 0.5 1Meg)')
        vdd = VSRC(self, '5V')

        # --------------------------------------------------
        # 3. 機能部品定義
        # --------------------------------------------------
        q = Q(self, ('NPN_STD'))
        c_in = C(self, "0.1u")
        c_out = C(self, "0.1u")
        r_bias_up = R(self, "62k")
        r_bias_dn = R(self, "10k")
        r_emitter = R(self, "220")
        r_collector = R(self, "1.5k")
        r_load = R(self, "1k")

        # --------------------------------------------------
        # 4. 共通ノード変数化宣言
        # --------------------------------------------------
        nvdd = Node(self, (), 'VDD')
        ngnd = Node(self, (), '0')

        # --------------------------------------------------
        # 5. 電源ノード宣言・接続
        # --------------------------------------------------
        Node(self, (nvdd, vdd.p, r_bias_up.p, r_collector.p))
        Node(self, (ngnd, vdd.m, r_bias_dn.m, r_emitter.m))

        # --------------------------------------------------
        # 6. 機能回路ノード接続
        # --------------------------------------------------

        # 入力接続
        Node(self, (vin.p, c_in.p))
        Node(self, (ngnd, vin.m))

        # 信号線接続
        nbias = Node(self, (c_in.m, r_bias_up.m, r_bias_dn.p, q.b))
        Node(self, (q.e, r_emitter.p))
        Node(self, (q.c, r_collector.m, c_out.p))

        # 出力接続
        Node(self, (c_out.m, r_load.p))
        Node(self, (ngnd, r_load.m))

        # --------------------------------------------------
        # 7. シミュレーション用パラメータ追加設定
        # --------------------------------------------------
        nbias.ic(3.0)

```

### 3.2 ループ構文を用いた回路生成時のルール

繰り返し構造（アレイ構造や多段フィルタ等）を `for` ループなどを用いて構築する場合も、**各ループイテレーション内で上記1～7の順序を維持して記述**します。

```python
def circuit(self, parameters=()):
    # 複数段のRCフィルタ動的生成
    prev_node = Node(self, (), 'IN')
    ngnd = Node(self, (), '0')

    for i in range(3):
        # 3. 機能部品定義
        r = R(self, '1k', f'R_{i}')
        c = C(self, '100p', f'C_{i}')

        # 6. 機能回路ノード接続
        Node(self, (prev_node, r.p))
        out_node = Node(self, (r.m, c.p), f'STAGE_{i}')
        Node(self, (c.m, ngnd))

        prev_node = out_node

```

### 3.3 部品定数・パラメータの表記ルール

* **基本ルール**: 変更しない固定定数は、可読性向上のため、`'10k'`, `'100p'`, `'1.5n'` などのSI接頭辞付き文字列（単位表現）を推奨します。

* **計算式・数値表現の容認**: 定数をプログラム内で動的に算出する場合やパラメータ連携を行う場合は、**計算式（例: `100 * 1e-6`）** や **数値（例: `1e3`, `1000`）** を使用することで、プログラム中で変更する可能性があることを示します。

```python
# 単位表現 (コードの中で変更しない定数)
r1 = R(self, '10k', 'R1')
c1 = C(self, '100p', 'C1')

# 計算式・数値表現 (計算を伴う場合)
cutoff_freq = 1e6
c_val = 1 / (2 * 3.14159 * 1000 * cutoff_freq)
c2 = C(self, c_val, 'C2')
r2 = R(self, 1e3, 'R2')
```

### 3.4 機能的なノード分割とわかりやすい変数名の付与

他者がコードを読んだ際にノードの機能や役割を直感的に理解できるよう、**部品の参照名(refdes)、ネット名(name)やコメントやの多用に頼るのではなく、機能を表すわかりやすい変数名を定義して代入**することで可読性が向上します。

また、1つの `Node` コンストラクタにすべての接続ピンを1行で詰め込むのではなく、**回路の機能単位で分割して記述・結合**します。これにより、各ブロックの役割が明確になり、後からの回路変更・挿入に対する保守性も高まります。

```python
# 推奨される記述例（機能ごとにNodeを分割し、役割を表す変数名を付与）
q1_bias = Node(self, (r1.m, r2.p))       # バイアス分圧点の生成
Node(self, (c1.m, q1.b, q1_bias))        # 入力カップリングとバイアス点とベースへの接続

# 避けるべき記述例（1行にすべての接続を詰め込み、機能的なまとまりが見えにくい）
Node(self, (c1.m, r1.m, r2.p, q1.b))
```

> **補足**: 単純な2素子間の直列接続など、文脈から役割が自明な箇所に限り、変数代入なしの匿名 `Node(self, (...))` を使用しても構いません。

## 4. 階層設計・アース・信号観測ルール

### 4.1 ブロック (`Block`) のインターフェース定義

* `Block` のピン定義はクラスプロパティとして指定します。

* 外部接続ピンの指定には必ず `Pin` オブジェクトを使用します。

```python
class LowPassFilter(Block):
    """5次ローパスフィルタブロック"""
    p_in  = Pin('IN', 1)
    p_out = Pin('OUT', 2)
    p_gnd = Pin('GND', 3)  # グランド引き継ぎ用ピン

    def circuit(self, parameters=()):
        # 内部回路構築...
        pass
```

### 4.2 グランド (`'0'`) の接続ルール（1点アース原則）

* **Block内での原則**: `Block` 内部では絶対グランド `'0'` を直接指定することを
極力避けます。代わりに **`p_gnd`（または `gnd`）等のピンを定義**し、内部素子の
グランド端子をそのピンに接続します。

* **Top層での集約**: 各 `Block` や電源の `gnd` ピンは Top 階層まで引き上げ、
**Top 階層にて1点アースとして `'0'` ノードにまとめて接続**します。

* **例外**: 寄生容量の追加や、テストベンチの都合など、シミュレーション上どうしても
各階層で絶対グランドへの直接落としが必要な場合は `'0'` を直接使用します。

```python
# 1. Block内: '0' を使わず gnd ピンへ接続
class SubModule(Block):
    p_in  = Pin('IN', 1)
    p_out = Pin('OUT', 2)
    p_gnd = Pin('GND', 3)

    def circuit(self, parameters=()):
        c1 = C(self, '10p')
        Node(self, (c1.m, self.p_gnd))  # '0' ではなく Block の gnd ピンに接続

# 2. Top内: 各モジュールの gnd ピンをまとめて '0' (絶対グランド) に接続
class TopCircuit(Ngspice):
    def circuit(self):
        mod1 = SubModule(self, refdes='U1')
        vin  = VSRC(self, '5V', 'VIN')

        # 5. 電源ノード宣言・接続 (1点アース)
        Node(self, (vin.m, mod1.p_gnd), '0')
```

### 4.3 観測信号の引き上げと Top でのノード命名規則

シミュレーション波形で特定の信号を観測・確認したい場合、下位 `Block` 内部でノード命名を行うと、SPICE出力時に複雑な階層プレフィックス（例: `X1_X2_NIN`）が付与され、探すのが困難になります。

* **推奨ルール**: 観測したい内部信号は `Block` の出力/観測用 **`Pin` として定義**して上位へ渡します。Top 階層まで持ってきた上で、**Top 階層の `Node` 接続で直感的な名前（`'VIN'`, `'VOUT'`, `'V_SENSE'` など）を付与**します。

```python
# Block 側: 観測したい信号を Pin として定義
class SensorFrontEnd(Block):
    p_in   = Pin('IN', 1)
    p_out  = Pin('OUT', 2)
    p_diag = Pin('DIAG', 3)  # 内部観測用ピン

    def circuit(self, parameters=()):
        r_sens = R(self, '1k')
        # 内部ノードを p_diag ピンへ接続
        Node(self, (r_sens.m, self.p_diag))

# Top 側: Topで Pin を Node に繋ぎ、ネット名を命名
class TbSensor(Ngspice):
    def circuit(self):
        afe = SensorFrontEnd(self, refdes='U1')

        # Top階層でノード命名することにより、SPICE波形上で 'V_DIAG' としてダイレクトに観測可能
        Node(self, (afe.p_diag, ), 'V_DIAG')
        Node(self, (afe.p_out, ), 'VOUT')
```

## 5. NASU v0.1 機能の記述ルール

### 5.1 No-Connect (NC) ピンの明示宣言

使用しないICなどの空きピンは、オープン状態で放置せず `NC()` を用いて明示的に宣言します。

* **記述箇所**: **必ず `circuit()` メソッドの内部**で宣言します（`model()` 内ではありません）。

* オプションでダミープルダウン抵抗値 `r='10G'` などの指定が可能です。

```python
from nasu.core import Part, Block, Pin, NC

class CustomOpAmp(Part):
    inp = Pin('+', 1)
    inm = Pin('-', 2)
    out = Pin('OUT', 3)
    nc1 = Pin('NC1', 4)
    nc2 = Pin('NC2', 5)

class TestOpAmp(Block):
    p_in = Pin('IN', 1)
    p_out = Pin('OUT', 2)

    def circuit(self, parameters=()):
        u1 = CustomOpAmp(self);
        # ★ circuit() 内で NC() を呼び出す
        NC(u1.nc1, u1.nc2, r='10G')
```

> **注意**: `NC` 宣言されたピンを誤って `Node` の接続リストに加えると、ビルド時に `RuntimeError` が発生して誤接続を検知できます。

### 5.2 KiCad エクスポート用属性 (`physical`)

PCB設計（KiCad連携）を行うコンポーネントには、クラス属性 `physical` でフットプリントライブラリ名を指定します。`physical` はコンストラクタのキーワード引数として指定できません。

```python
from nasu.ngspice import R, C


class BoardR(R):
    physical = 'Resistor_SMD:R_0805_2012Metric'


class BoardC(C):
    physical = 'Capacitor_SMD:C_0603_1608Metric'
```

回路の `circuit()` 内では、定義した部品を通常どおり生成します。

```python
r1 = BoardR(self, '10k', 'R1')
c1 = BoardC(self, '0.1u', 'C1')
```

### 5.3 実受動素子 (`real_rc`)

実部品のばらつきシミュレーション時には `nasu.real_rc` の素子を使用し、`series` や `tol` を指定します。

```python
from nasu.real_rc import R as RealR, C as RealC

# E12系列・公差±5% の抵抗
r_real = RealR(self, '10k', series='E12', tol=0.05)
```

### 5.4 解析実行コマンド (`.tran`, `.ac` 等) の呼び出し位置

* `.ac()`, `.tran()`, `.dc_lin()` などの解析実行メソッドは、`circuit()` 内に記述してはいけません。

* 必ず Top クラスをインスタンス化し、ネットリスト構成を確定した後に実行します。

```python
if __name__ == '__main__':
    # 1. Top クラスのインスタンス化 (この時点で circuit() が実行される)
    top = TbAmplifier()

    # 2. ネットリスト解決
    top.create_netlist()

    # 3. 解析実行コマンドは Top インスタンス化の後に記述する
    top.tran('0.1n', '10u')
    # top.ac('DEC', 10, '1k', '100Meg')
```

## 6. アンチパターンとグッドプラクティス (Anti-Patterns vs Good Practices)

### ❌ アンチパターン 1: 下位Block内での '0' の多用と無秩序な接続

```python
# 悪い例: 下位Block内で直接 '0' に接続してしまう
class SubFilter(Block):
    def circuit(self):
        c1 = C(self, '100p')
        Node(self, (c1.m, ), '0')  # 1点アースの管理が困難になる
```

### ⭕ グッドプラクティス

```python
# 良い例: 下位Blockでは gnd ピンに接続し、Topで '0' にまとめる
class SubFilter(Block):
    p_gnd = Pin('GND', 3)
    def circuit(self):
        c1 = C(self, '100p')
        Node(self, (c1.m, self.p_gnd))  # gnd ピンへ接続
```

### ❌ アンチパターン 2: `circuit()` 内での `.tran()` や `.ac()` の呼び出し

```python
# 悪い例: circuit() の中でシミュレーションを実行しようとする
class MyTop(Ngspice):
    def circuit(self):
        # ...回路記述...
        self.tran('0.1n', '10u')  # エラーまたは意図しない動作の原因
```

### ⭕ グッドプラクティス

```python
# 良い例: Top インスタンス化の後に実行コマンドを記述する
if __name__ == '__main__':
    top = MyTop()
    top.tran('0.1n', '10u')  # Top インスタンス化後に呼び出す
```

### ❌ アンチパターン 3: `NC()` を Partに`circuit()`を作り、その中に記述する

```python
# 悪い例: Partの中に circuit()を作り NC() を書いてしまう
class MyIC(Part):
    nc1 = Pin('NC1', 4)
    def circuit(self, parameters):  # 誤り
        NC(self.nc1)  # 誤り
```

### ⭕ グッドプラクティス

```python
# 良い例: Block, Topの中の circuit() の中で NC() を宣言する
class MyIC(Part):
    nc1 = Pin('NC1', 1)

class MyBlock(Block):
    nin = Pin('NIN', 1)
    def circuit(self, parameters=()):
        u1 = MyIC(self)
        NC(u1.nc1)  # 正しい位置
```

## 7. まとめ・チェックリスト

コードのコミット・レビュー時には以下の内容を確認してください。

* [ ] クラス名は `PascalCase`、変数名は `snake_case` になっているか？

* [ ] 複雑なノード接続は機能単位に分割され、役割を表す変数名に代入されているか？

* [ ] `circuit()` 内が **推奨7ステップ順** (ループ処理時も同順) に沿って記述されているか？

* [ ] **`circuit()` 内に `.ac()` や `.tran()` などの解析実行コマンドが含まれていないか**？

* [ ] **`Block` 内で直接 `'0'` ノードを使わず、`gnd` ピン経由で Top 層での 1点アースに集約されているか**？

* [ ] **観測したいシミュレーション信号は `Pin` で Top 層まで引き上げて命名されているか**？

* [ ] **`NC()` 宣言は `model()` 内ではなく `circuit()` 内で行われているか**？
