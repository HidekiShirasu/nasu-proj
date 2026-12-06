# NASU ユーザーマニュアル（バージョン0.1）

本書では、Pythonを使ってSPICEネットリストを生成するフレームワーク「**NASU**」の基本的な構文、主要機能、使用例を説明します。説明対象はNASU 0.1です。

## 文字による回路記述方法

文字を使った回路記述方法として、デジタル回路では、VHDLやVerilogなどの回路技術言語が既に一般的になっています。一方アナログ回路の分野で回路技術言語による回路設計は一般的でなく、回路図からSPICEネットリスト形式（部品：ネット名）は長年使われてきました。しかし、ネットリストは人間にとって見づらく、階層構造や再利用性に劣ります 。一方部品シンボルを線で接続する回路図表記はとても視覚的にわかりやすいため今でもアナログ回路設計では広く使われています。一方ほとんどの回路図ツールは他社製品との互換性が限定されており、シンボル・回路図の再利用性が良いとは言えない状況です。NASUではPythonの文法を利用し、回路図作成の手順（部品を呼び出す → 線で接続する → 線に名前をつける → 部品番号を振る）に基づき、記述方法を改善し、回路図に近い可読性とプログラミング言語のような再利用性を持った記述方法にしています 。

配線をネット名ではなく **ノード（接点）** と呼び、部品定義とネット接続を分離しています 。

### 適用例1: シンプルなRLC回路の比較

**従来のSPICEネットリスト**

```text
R1 NIN N1 10
L1 N1 N2 1n
C1 N2 NOUT 100p
C2 NIN NOUT 10p
```

**NASUの記述方法**

```python
r1 = R(self, 10)
l1 = L(self, '1n')
c1 = C(self, '100p')
c2 = C(self, '10p')

n_in = Node(self, (r1.p, c2.p), 'NIN')
Node(self, (r1.m, l1.p))
Node(self, (l1.m, c1.p))
n_out = Node(self, (c1.m, c2.m), 'NOUT')
```

このコードはTopまたはBlockの `circuit` メソッド内に記述する部分例です。`R`、`L`、`C`、`Node` のimportと親クラスの定義は省略しています。

一見、行数が増えているため、難しく感じるかもしれません。しかし、回路を理解するためのトポロジーは後半の4行に集約されています。これくらいの回路ではNASUのメリットが見えにくいかもしれません。次に、このRLC回路を2段カスケード接続する例を示します。

**従来のSPICEネットリスト**

```text
* RLC1
R1 NIN N1 10
L1 N1 N2 1n
C1 N2 N3 100p
C2 NIN N3 10p

* RLC2
R2 N3 N4 56
L2 N4 N5 1.5n
C2 N5 NOUT 330p
C3 N3 NOUT 7.5p
```

**NASUの記述方法**

```python
# 1段目
r1 = R(self, 10)
l1 = L(self, '1n')
c1 = C(self, '100p')
c2 = C(self, '10p')
Node(self, (r1.p, c2.p), 'NIN')
Node(self, (r1.m, l1.p))
Node(self, (l1.m, c1.p))
n_mid = Node(self, (c1.m, c2.m), 'NMID') #2段目と接続するために中間ノードを代入

# 2段目は1段目をコピーして、入出力の接続関係を修正するだけでよい
r2 = R(self, 56)
l2 = L(self, '1.5n')
c3 = C(self, '330p')
c4 = C(self, '7.5p')
Node(self, (mid, r2.p, c4.p)) #中間ノードを追加し、2段目の入力にする。
Node(self, (r2.m, l2.p))
Node(self, (l2.m, c3.p))
Node(self, (c3.m, c4.m), 'NOUT')
```

後段の接続では、前段の出力Nodeを変数 `n_mid` で再利用しています。Nodeの明示名は回路内で重複させず、段間を接続するNodeオブジェクトを受け渡して回路をつなぎます。部品インスタンスの参照名はNASUが自動採番します。

### 変数と再定義に関する仕組み

Pythonは文を上から順に実行するため、変数を再代入できます。これによって、同じトポロジーの
回路をコピーしたりPythonのループを活用することで効率よく複数の回路を記述することができます。

このように、NASUはPythonの構文を利用した回路記述構文ですが、構文ルールはSPICEネットリストのようなコンピュータが理解するための構文でなく、人が間違いを起こさず回路設計できるよう、回路図を作成するプロセスに非常によく似たプロセスになるよう構文ルールを工夫しており、可読性・保守性を重視した回路記述言語になっています。

## 実行方法

仮想環境を有効化した後、Pythonファイルを次のように実行します。

```powershell
python filename.py
```

### 動作環境とインストール

NASU 0.1.0はPython 3.10以降を必要とします。NgspiceまたはLTspiceの解析機能を使う場合は、対応するシミュレータも別途インストールしてください。ネットリスト自体はPythonから生成されます。

NASU本体にPythonの追加実行時依存パッケージはありません。リポジトリのルートで仮想環境を作成し、NASUを編集可能モードでインストールします。

Windows PowerShell:
```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

macOS / Linux:
```sh
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

PowerShellの実行ポリシーにより仮想環境を有効化できない場合は、仮想環境のPythonを直接指定して実行できます。

```powershell
.\.venv\Scripts\python.exe filename.py
```

NgspiceとLTspiceの実行ファイルはPATHおよびOSの既定の場所から自動検出します。明示的に指定する場合は解析メソッドの `executable` キーワード引数、または環境変数 `NASU_NGSPICE_CMD` / `NASU_LTSPICE_CMD` を使えます。コマンド文字列には追加引数を指定できますが、パイプ等のシェル構文は使えません。必要な場合はラッパー実行ファイルを指定してください。Windowsの `.bat` / `.cmd` はシェルを介するため指定できません。

環境変数による指定例：

```powershell
$env:NASU_NGSPICE_CMD = 'ngspice'
$env:NASU_LTSPICE_CMD = '"C:\Program Files\ADI\LTspice\LTspice.exe"'
python.exe filename.py
```

macOS / Linuxでは、同じ環境変数を次のように設定できます。

```sh
export NASU_NGSPICE_CMD='ngspice'
python filename.py
```

解析メソッドはネットリストを生成してシミュレータを呼び出します。既定ではカレント
ディレクトリで実行し、結果のファイルもカレントディレクトリに保存されます。
ファイルを別ディレクトリに保存する方式は現在開発中であるため、実際のコードと
リリース後の挙動は変更する可能性があります。

#### 解析実行メソッド一覧

ngspiceとLTspiceは共通の解析メソッドを持ちますが、バックエンドにより使えるメソッドは異なります。`*_str` メソッドは、解析コマンドの引数部分をテキストでそのまま渡します（ngspiceは `.control` 内の `TRAN ...` 等、LTspiceは `.tran ...` 等として出力）。

| メソッド | 引数 | 解析 | 備考 |
| :---- | :---- | :---- | :---- |
| `tran(tstep, tstop, tstart=0 ...)` / `tran_str(text)` | 時間刻み、終了時間 | 過渡解析 | ngspiceの `tran()` は `tmax`、`uic` も指定可。 |
| `ac(sweep_type, points, start_freq, stop_freq)` / `ac_str(text)` | `'DEC'`, 10, `'10'`, `'1MEG'` | AC解析 | |
| `noise(src, out, ref='0', sweep_type, points, start_freq, stop_freq)` / `noise_str(text)` | | ノイズ解析 | |
| `dc_lin(var_name, start, stop, step, nest=())` / `dc_str(text)` | | DCスイープ（線形/テキスト） | ngspiceの `dc_lin` は `DC var start stop step`（`LIN` なし）。 |
| `dc_oct` / `dc_dec(var_name, start, stop, step, nest=())` | | DCスイープ（オクターブ/デケード） | LTspiceのみ。 |
| `dc_list(var_name, values, nest=())` | | DCスイープ（値リスト） | LTspiceのみ。 |
| `op()` | | 動作点解析 | |
| `tf_str(text)` | `<出力> <入力源>` | 伝達関数解析 | |
| `four_str(text)` | | フーリエ解析 | LTspiceは `.four`（`.tran` と併用）。ngspiceは `four_str(text, tran, n=9)` で `TRAN` と `FOURIER` を実行。 |
| `four(freq, var_list, n=9, *, tran)` | | フーリエ解析（ngspiceのみ） | `tran` は過渡解析の引数テキスト（例 `'1u 10m'`、必須）。 |
| `net_str(text)` | | ネットワークパラメータ（`.net`） | LTspiceのみ。 |

`func()` と `ic()` は解析を実行せず、`.func`/`.ic` 文を設定リストへ追加します。

ngspiceはDCスイープの `OCT`、`DEC`、`LIST` 構文をサポートしません。`dc_str()` にこれらを指定しても実行できません。

ngspiceの出力ファイル名は `<name>_tran`、`_AC`、`_NOISE`、`_DC`、`_OP`、`_TF`、`_FOUR` で、戻り値は `ResultData` です。LTspiceはRAWファイルパスの文字列を返します。

#### シミュレータの利用可否確認

シミュレータが検出できるかどうかを事前に確認するには `is_available()` クラスメソッドを使います。

```python
from nasu.ngspice import Ngspice
from nasu.ltspice import LTspice

print(Ngspice.is_available())   # True / False
print(LTspice.is_available())   # True / False
```

詳細な検出状態は `python -m nasu.doctor` コマンドで確認できます。

```powershell
python -m nasu.doctor
```

OS・シミュレータごとの検出状態（`AVAILABLE` / `NOT_FOUND` / `MISCONFIGURED`）、解決経路、設定エラーへの対処案内が表示されます。


### クイックスタート (Hello World 回路例)

1MHz / 1Vpp（振幅 0.5V）の正弦波信号源 (${V}_{I}N$ + ${R}_{S}=50Ω$) と 50Ω 負荷 (${R}_{L}=50Ω$) の間に T型 3dB アッテネータ（${R}_{left}={R}_{right}≈8.55Ω$, ${R}_{middle}≈141.9Ω$）を挿入し、10μs 期間の過渡解析を実行する最小限の記述例です。

中間ノード（r_left.m や r_middle.p の接続点等）の名前指定は省略可能であり、名前を渡さない場合は自動採番ノードとして処理されます。また、回路全体で電位基準となる絶対グランド（GND）として、必ず '0' ノードの定義が必要です。

解析制御コマンド（過渡解析など）は、解析実行メソッド（`tran()` 等）を呼び出すと、ネットリスト生成とシミュレーション実行が行われます。

```python
from nasu.core import Node
from nasu.ngspice import Ngspice, R, VSRC

class TbTAttenuator3dB(Ngspice):
    def circuit(self):
        # 1. 1MHz / 1Vpp (振幅 0.5V) の正弦波入力源と 50Ω ソース抵抗の定義
        vin = VSRC(self, 'SIN(0 0.5 1Meg)', 'VIN')
        rs  = R(self, '50', 'RS')                     # ソース抵抗 50Ω

        # 2. T型 3dB アッテネータ構成抵抗 (Z0=50Ω)
        r_left   = R(self, '8.55', 'R_LEFT')          # 入力側シリーズ抵抗
        r_right  = R(self, '8.55', 'R_RIGHT')         # 出力側シリーズ抵抗
        r_middle = R(self, '141.9', 'R_MIDDLE')       # シャント抵抗

        # 3. 負荷抵抗 (50Ω)
        rl = R(self, '50', 'RL') 
        # 4. ノード接続
        Node(self, (vin.p, rs.p), 'IN')               # 入力ノード 'IN'
        Node(self, (rs.m, r_left.p))                  # rs と r_left の間 (自動採番)
        Node(self, (r_left.m, r_right.p, r_middle.p)) # アッテネータ内部中間ノード (自動採番)
        Node(self, (r_right.m, rl.p), 'OUT')          # 出力ノード 'OUT'
        Node(self, (vin.m, r_middle.m, rl.m), '0')    # ★必須: 絶対グランド '0' の定義


if __name__ == '__main__':
    top = TbTAttenuator3dB()
    # ネットリストを生成し、10μsの過渡解析を実行
    top.tran('0.1n', '10u')
```

## 構造（標準構成クラス）

NASUの回路は、Part、Block、Nodeを組み合わせて記述し、Topを起点にネット接続を解決してネットリストを生成します。PinはPartやBlockが持つ端子です。

### Partの定義

Partは抵抗やコンデンサなどの部品、SPICEモデル、サブサーキットモデルを表します。部品クラスではPinを定義し、必要に応じて接頭辞やモデル処理を指定します。回路を構築するときにPartをインスタンス化すると、親となるBlockまたはTopに登録されます。インスタンス化時には参照名の割り当てやPinの複製、パラメータの設定が行われます。

Partをインスタンス化した時点では、SPICEネットリストの部品行はまだ生成されません。回路全体の接続が解決された後、ネットリスト生成時に部品行へ変換されます。

### Blockの定義

BlockはPartや子Block、Nodeをまとめる再利用可能な回路階層です。外部階層と接続するPinをクラスに定義し、`circuit(self, parameters)` に内部回路を記述します。Blockをインスタンス化すると親に登録され、Pinがインスタンス用に複製された後、`circuit` が呼び出されて内部回路が組み立てられます。

#### Blockへのparametersの渡し方

Blockのコンストラクタでは、回路固有の値を第2引数 `parameters` に1つ渡します。NASUは `parameters` がタプルでなければ、内部で1要素のタプルに変換してから `circuit(parameters)` を呼び出します。このため、辞書を渡した場合でも `circuit` が受け取るのは辞書そのものではなく、辞書を1つ含むタプルです。

```python
from nasu.core import Block


class BandFilter(Block):
    def circuit(self, parameters):
        band = parameters[0]  # 受け取る値は (辞書,) なので辞書を取り出す
        resistance = band['R']
        capacitance = band['C']
        # resistance と capacitance を使って部品を生成する


band_parameters = {'R': '10k', 'C': '22n'}
filter1 = BandFilter(self, band_parameters, refdes='FILTER1')
```

上の呼び出しでは `circuit` に `({'R': '10k', 'C': '22n'},)` が渡されます。したがって、辞書のキーを読むには `parameters['R']` ではなく、先に `parameters[0]` から辞書を取り出します。取り出した辞書を子Blockに渡した場合も、子Blockごとに同じ変換が行われるため、その子Blockの `circuit` でも `parameters[0]` から取り出してください。

複数の値を渡す場合は、呼び出し側でタプルにまとめ、受け取り側でアンパックできます。

```python
class ResistorBlock(Block):
    def circuit(self, parameters):
        resistance, ref = parameters
        # resistance と ref を使って部品を生成する


resistor = ResistorBlock(self, ('10k', 'R1'))
```

NASUは渡された値を複数の位置引数へ展開しません。`Block(parent, value1, value2)` のようには呼び出さず、複数の値は1つのタプルにまとめてください。また、すでにタプルを渡した場合は、そのタプルは追加で包まれません。

Blockの定義・インスタンス化の段階では、回路構成を保持します。階層内のネット解決とSPICEネットリストのテキスト生成は、Topからネットリスト生成処理を実行したときに行われます。

## SPICEデバイス定義と端子名

NASUのSPICEバックエンドには、SPICEの基本デバイスに対応するPartが用意されています。`nasu.ngspice`や`nasu.ltspice`から使用するデバイスをimportし、Nodeで接続するときは、各デバイスが定義している端子属性名を使います。端子の属性名と順序はデバイスごとに異なります。回路図上の呼び名（例：ダイオードのanode/cathode）をそのまま属性名として使えるとは限りません。

### 2端子デバイス（Part2）

`Part2`は2端子デバイスの基底クラスで、端子属性は `p`（1番端子）と `m`（2番端子）です。NASUの `R`（抵抗）、`C`（コンデンサ）、`L`（インダクタ）、`VSRC`（独立電圧源）、`ISRC`（独立電流源）はこの形式を使用します。

```python
r1 = R(self, '10k')
c1 = C(self, '100n')
Node(self, (r1.m, c1.p), 'RC')
```

### デバイスごとの端子属性

次の表はNASUの標準SPICEデバイス定義で使用するPythonの端子属性名と、SPICEネットリスト上の端子順です。たとえばダイオード `D` は `a`（アノード、1番）と `k`（カソード、2番）であり、`anode` や `cathode` という属性はありません。MOSFET `M` は `d`（ドレイン）、`g`（ゲート）、`s`（ソース）、`b`（バルク）の順、BJT `Q` は `c`（コレクタ）、`b`（ベース）、`e`（エミッタ）の順です。

| NASUデバイス | SPICE種類 | 端子属性（定義順） |
| :--- | :--- | :--- |
| `R`, `C`, `L`, `VSRC`, `ISRC` | 抵抗、コンデンサ、インダクタ、独立電圧源、独立電流源 | `p`, `m` |
| `D` | ダイオード | `a`, `k` |
| `JFET` | 接合型FET | `d`, `g`, `s` |
| `M` | MOSFET | `d`, `g`, `s`, `b` |
| `Q` | 3端子BJT | `c`, `b`, `e` |
| `Q4` | 基板端子付き4端子BJT | `c`, `b`, `e`, `blk` |
| `O` | 損失のある伝送線路 | `ap`, `am`, `bp`, `bm` |
| `S` | 電圧制御スイッチ | `p`, `m`, `inp`, `inm` |
| `W` | 電流制御スイッチ | `p`, `m` |
| `T` | 理想変圧器 | `ap`, `am`, `bp`, `bm` |
| `VCVS` | 電圧制御電圧源（SPICE E素子） | `p`, `m`, `inp`, `inm` |
| `VCCS` | 電圧制御電流源（SPICE G素子） | `p`, `m`, `inp`, `inm` |
| `CCCS` | 電流制御電流源（SPICE F素子） | `p`, `m` |
| `CCVS` | 電流制御電圧源（SPICE H素子） | `p`, `m` |

`K`（相互インダクタ結合）はインダクタ間の結合を指定するデバイスで、通常の端子Pinは持ちません。`U`（均一RC線路）はNgspiceバックエンドのデバイスで、端子属性は `p`, `m`, `g` です。使用するシミュレータバックエンドが対応するデバイスを確認してください。

```python
from nasu.ngspice import D, M, Q, R

d1 = D(self, '1N4148')
m1 = M(self, 'NMOS_MODEL')
q1 = Q(self, 'NPN_MODEL')
r1 = R(self, '1k')

Node(self, (d1.a, m1.d), 'ANODE_DRAIN')
Node(self, (d1.k, q1.b), 'CATHODE_BASE')
Node(self, (m1.g, q1.c, r1.p), 'CONTROL')
```

デバイスのモデル名や値は各Partのコンストラクタに渡し、端子接続には表の属性名を使います。サブサーキットを使うカスタムPartでは、Pin番号を`.SUBCKT`宣言の端子順に合わせて定義します（「Partの定義・呼び出し」を参照）。

### Nodeによる接続

NodeはPinや既存Nodeをまとめ、電気的な接続関係を表します。`Node(parent, connections, name='Auto')` の `connections` には接続するPinまたはNodeを指定し、名前は第3引数に指定します。名前を省略すると自動採番され、`'0'` はSPICEのグランドになります。

Nodeの生成時には接続関係を登録します。階層をまたぐNodeの結合、接続の平坦化、最終的なネット名の割り当ては、その場ではなく `create_net()` などのネット解決処理で行われます。したがってNodeの記述だけでSPICEネットリストが生成されるわけではありません。

### Topの定義と処理の流れ

Topは回路全体を保持する最上位階層です。通常は `Top` そのものではなく、`Ngspice` や `LTspice` などのバックエンドを継承し、`circuit(self)` に最上位の部品・Block・Nodeを記述します。Topのインスタンス生成時に `circuit` が呼び出され、回路構成が作られます。

ネットリスト生成から解析までの主な流れは次のとおりです。

1. Part／Blockのインスタンス化とNodeの記述により、回路構成を登録します。
2. `create_net()` などのネット解決処理でNode階層を平坦化し、Pinへネット名を割り当てます。
3. ネットリスト生成処理で、部品の接続先ネット名とパラメータをテキストにします。Ngspice／LTspiceでは `create_netlist()` がネットリストを組み立て、解析メソッド（例：`tran()`、`ac()`）は解析コマンドを含めてシミュレータを呼び出します。

### エラーチェックと未接続ピン

接続や回路生成に関するチェックは、すべて部品を記述した時点で完了するわけではありません。

* **NC PinをNodeへ追加した場合：** Node生成時に `RuntimeError` になります。
* **Nodeへ接続済みのPinを後からNC宣言した場合：** NC宣言自体ではなく、ネットリスト生成時のチェックで `RuntimeError` になります。
* **未接続Pinがある場合：** ネット解決／ネットリスト生成時に警告が出て、通常の未接続Pinは `OPEN` ネットに割り当てられます。NC宣言されたPinは未接続Pinの警告・`OPEN` 割り当ての対象外です。

このように、回路記述は構成の登録、ネット解決、ネットリスト生成、解析実行の段階を経ます。エラーや警告が発生した場合は、どの処理段階で検出されたかを確認してください。

## サンプルコードと適用例

### 抵抗分圧回路

```python
from nasu.core import Block, Node
from nasu.ltspice import LTspice, R, VSRC

class RDivider(LTspice):
    def circuit(self):
        vin = VSRC(self, '3.0Volt', 'VIN')
        r1 = R(self, '1.0ohm', 'R1')
        r2 = R(self, '2.0ohm', 'R2')
        
        Node(self, (vin.p, r1.p), '1')
        Node(self, (r1.m, r2.p), '2')
        Node(self, (r2.m, vin.m), '0')

Cir = RDivider()
Cir.create_netlist()
Cir.dc_lin('VIN', '0', '1', '0.1')
```

### 5次ローパスフィルタの例

以下は、50Ωの信号源抵抗・負荷抵抗で終端したラダー型ローパスフィルタの例です。表の定数を選んで回路を構成します。

| 型 | C1 | L2 | C3 | L4 | C5 |
| :---- | :---- | :---- | :---- | :---- | :---- |
| **ベッセル型** | 55 pF  | 403 nH  | 256 pF  | 884 nH  | 719 pF  |
| **バタワース型** | 197 pF  | 1,288 nH  | 637 pF  | 1,288 nH  | 197 pF  |
| **チェビシェフ型** | 479 pF  | 1,149 nH  | 766 pF  | 1,149 nH  | 479 pF  |

```python
from nasu.core import Node
from nasu.ngspice import Ngspice, R, L, C, VSRC


class ButterworthLpf5(Ngspice):
    name = 'butterworth_lpf5'

    def circuit(self):
        vin = VSRC(self, 'DC=0 AC=1', refdes='VIN')
        rs = R(self, '50', refdes='RS')
        c1 = C(self, '197p', refdes='C1')
        l2 = L(self, '1288n', refdes='L2')
        c3 = C(self, '637p', refdes='C3')
        l4 = L(self, '1288n', refdes='L4')
        c5 = C(self, '197p', refdes='C5')
        rl = R(self, '50', refdes='RL')

        Node(self, (vin.p, rs.p), 'IN')
        Node(self, (rs.m, c1.p, l2.p), 'N1')
        Node(self, (l2.m, c3.p, l4.p), 'N2')
        Node(self, (l4.m, c5.p, rl.p), 'OUT')
        Node(self, (vin.m, c1.m, c3.m, c5.m, rl.m), '0')


if __name__ == '__main__':
    top = ButterworthLpf5()
    result = top.ac('DEC', 10, '10', '100Meg')
```

## 回路設計・シミュレーションプロセス

実際にNASUを使って回路設計・シミュレーションを行うプロセスを順に追って説明します。

主な流れは以下のようになります。

1. Partの定義・呼び出し
2. Block内に回路作成
3. Top内にテストベンチ用回路・シミュレーション条件指定
4. シミュレーション実行
5. 波形確認

ここで、4, 5はLtspiceやNgspiceのようなシミュレーションツールの呼び出し、保存されたrawデータをツールを使って波形表示、確認するため、NASUで行う作業は、1～3の部分になります。

### Partの定義・呼び出し

ここでは回路作成で使用する最下位層となる部品の定義・呼び出しを行います。すでに、nasu.ngspiceやnasu.ltspice内にはRLCやVSRCなどの基本的なspiceのモデルが記述されていますので、それらのモデルを使う場合は、下記のようなインポート文を挿入するだけです。また、自分や他人が作成したPartライブラリやBlockを呼び出す際もimport文で呼び出すことになります。

**ngspiceの例**

```python
# NgspiceのSPICEモデルの呼び出し
from nasu.ngspice import R, L, C, VSRC

# ユーザーライブラリからの呼び出し
from user_lib import ActiveLPF
```

**ltspiceの例**

```python
# LTspiceのSPICEモデルの呼び出し
from nasu.ltspice import R, L, C, VSRC

# ユーザーライブラリからの呼び出し
from user_lib import ActiveLPF
```

標準のSPICEライブラリで定義されていないモデルや市販の部品のモデルを利用する際には、バイポーラトランジスタやFETのようにSPICEのモデルのパラメータを参照するだけの場合と、サブサーキットを使った方法で記述の方法が分かれます。例えばメーカ提供の部品のSPICEライブラリがサブサーキットで記述されている場合は以下のようにPartを定義します。

**SPICEサブサーキット**

```text
.SUBCKT OPAMP + - VP VM OUT
* ここに内部回路が記述されている
.ENDS
```

**NASUのPart定義**

```python
from nasu.core import Part, Pin
from nasu.spice import SpicePartMixin


class UserOpamp(SpicePartMixin, Part):
    prefix = 'X'
    value = 'OPAMP'
    inp = Pin('+', 1)
    inm = Pin('-', 2)
    vp = Pin('VP', 3)
    vm = Pin('VM', 4)
    out = Pin('OUT', 5)
```

クラス名 `UserOpamp` は任意です。`prefix` にはSPICEサブサーキット呼び出しの接頭辞 `X` を指定します。Pinの `number` は、`.SUBCKT` 宣言の端子順序に合わせます。実際に使うには、`.SUBCKT` を含むライブラリファイルもシミュレータへ読み込ませてください。

サブサーキットにパラメータを渡さない場合は、クラス宣言に `value` としてサブサーキット名を指定します。インスタンス生成時にサブサーキット名を渡す必要はありません。

```python
opamp = UserOpamp(self)  # .SUBCKT OPAMPを呼び出す
```

サブサーキットにパラメータを渡す場合は、コンストラクタの第2引数にサブサーキット名とパラメータを指定します。タプルの先頭がサブサーキット名で、続く要素がパラメータです。パラメータの記法は、使用するシミュレータとサブサーキット定義に合わせてください。

```python
opamp = UserOpamp(self, ('OPAMP', 'GAIN=10'))
```

この場合、呼び出しに使うサブサーキット名はコンストラクタ引数で指定するため、クラス宣言の `value` だけではパラメータを渡せません。

### Block内に回路生成

Blockに回路生成するには、circuitメソッドの定義で記述します。circuitメソッドは引数を定義し、様々なバリエーションの回路図を作成することができますが、ここでは引数なしの回路図生成について説明します。また、BlockはSPICEのサブサーキットのように階層構造で記述することができます。基本となるBlockはTopや上位のBlockとの接続を行うためのPinを定義し、そのあとcircuitメソッドで回路を定義します。大まかには以下の流れになります。NodeはPinや部品の情報を使うためこの順番で記述する必要があります。

* Pinの定義
* 部品の定義
* Nodeの定義

Pinの定義はBlockクラスのテンプレートプロパティとして定義します。定義の方法はPartでのPin定義の方法と同じであるため割愛します。

次に部品の定義になります。これは、Partやすでに作成済みのBlockをcircuitメソッド内でコンストラクタによって呼び出す書き方になります。

`circuit(self, parameters)` 内で部品や子Blockを生成し、NodeでBlockの外部Pinと内部回路を接続します。引数には第2引数の `parameters` を受け取ります。次の例は、RCフィルタをBlockとして定義し、Topから利用する一式の例です。

```python
from nasu.core import Block, Node, Pin
from nasu.ngspice import Ngspice, R, C, VSRC


class RCFilter(Block):
    inp = Pin('IN', 1)
    out = Pin('OUT', 2)
    gnd = Pin('GND', 3)

    def circuit(self, parameters):
        r1 = R(self, '1k', refdes='R1')
        c1 = C(self, '1u', refdes='C1')

        Node(self, (self.inp, r1.p), 'IN')
        Node(self, (r1.m, c1.p, self.out), 'OUT')
        Node(self, (self.gnd, c1.m), '0')


class RCFilterTest(Ngspice):
    name = 'rc_filter'

    def circuit(self):
        vin = VSRC(self, 'SIN(0 1 1k)', refdes='VIN')
        filter1 = RCFilter(self, refdes='FILTER')
        rl = R(self, '10k', refdes='RL')

        Node(self, (vin.p, filter1.inp), 'IN')
        Node(self, (filter1.out, rl.p), 'OUT')
        Node(self, (vin.m, filter1.gnd, rl.m), '0')


if __name__ == '__main__':
    top = RCFilterTest()
    result = top.tran('1u', '10m')
```

BlockのPinは外部との接続端子です。内部NodeでBlockのPinを部品へ接続し、Top側ではBlockのPinを他の部品やNodeへ接続します。Nodeを変数に代入すると、後続の接続でそのNodeを再利用できます。

### Top内にテストベンチ用回路・シミュレーション条件を指定

Blockを作成したら、それをTop層で呼び出して、シミュレーション用のテストベンチ回路やシミュレーション条件を記述します。Top層のクラス宣言は通常、nasu.coreのTopを継承するのではなく、シミュレーション用のメソッドが定義されている、nasu.ngspiceやnasu.ltspiceにあるNgspice, LTspiceクラスを継承して作成します。

次はテストベンチ用Topクラスの骨組みです。ライブラリやincludeファイルは使用するファイル名に置き換えてください。

```python
from nasu.ltspice import LTspice


class TbUserBlock(LTspice):
    """User Block Simulation test bench"""
    name = 'TbUserBlock'
    include = ['user_defined_part.cir']
    library = ['user_defined_model.lib']

    def circuit(self):
        pass
```

### ngspiceによる記述例

以下は、正弦波電圧源と抵抗・コンデンサで構成したRC回路を記述し、過渡解析を実行する例です。`Ngspice` を継承したクラスの `circuit` メソッドに部品とNodeを記述し、`tran` メソッドで解析します。

```python
from nasu.core import Node
from nasu.ngspice import Ngspice, R, C, VSRC


class RcCircuit(Ngspice):
    def circuit(self):
        vin = VSRC(self, 'SIN(0 1 1k)', refdes='VIN')
        r1 = R(self, '1k', refdes='R1')
        c1 = C(self, '1u', refdes='C1')

        Node(self, (vin.p, r1.p), 'IN')
        Node(self, (r1.m, c1.p), 'OUT')
        Node(self, (vin.m, c1.m), '0')


if __name__ == '__main__':
    top = RcCircuit()
    result = top.tran('1u', '10m')
```

`tran` は過渡解析を実行し、解析結果を扱うオブジェクトを返します。実行環境からngspiceを呼び出せるように設定してください。

### LTspiceによる記述例

同じRC回路をLTspiceで解析する例です。回路の記述はバックエンドに対応する部品クラスをインポートし、`LTspice` を継承して行います。

```python
from nasu.core import Node
from nasu.ltspice import LTspice, R, C, VSRC


class RcCircuit(LTspice):
    def circuit(self):
        vin = VSRC(self, 'SIN(0 1 1k)', refdes='VIN')
        r1 = R(self, '1k', refdes='R1')
        c1 = C(self, '1u', refdes='C1')

        Node(self, (vin.p, r1.p), 'IN')
        Node(self, (r1.m, c1.p), 'OUT')
        Node(self, (vin.m, c1.m), '0')


if __name__ == '__main__':
    top = RcCircuit()
    result_file = top.tran('1u', '10m')
```

`tran` は過渡解析を実行し、解析結果のrawファイル名を返します。実行環境からLTspiceを呼び出せるように設定してください。

### クラスリファレンス：Pin

#### 概要 (Overview)

**Pin（ピン）**は、NASUの回路記述における**最も細分化された最下位オブジェクト**です。抵抗、コンデンサ、トランジスタ、あるいはサブブロックなどの「部品（Part や Block）」が持つ **物理的・電気的な接続端点（端子）** を表現します。

NASUの設計思想に基づき、Pin オブジェクトが他の Pin と直接配線されることはありません。回路接続を行う際は、**必ず Node（節点）オブジェクトを経由して複数の Pin をタプルによってグループ化・結線する**という役割を持ちます。

#### 属性（Properties / Attributes）

| 属性名 (Attribute) | 型 (Type) | 説明   |
| :---- | :---- | :---- |
| name | str | ピンの識別名（例: '1', '2', ‘+’, ‘-‘, 'p', 'm', 'INP', 'OUT' など）。部品内でどの端子であるかを示します。SPICEで許容されている命名規則に従って定義できます。 |
| number | int / str | ピンの番号（端子番号）。SPICEネットリスト出力時にピンの並び順（端子順序）を正しく揃えるために使用されます。 |
| part (Parent) | Part / Block | このピンが所属している親部品（または親ブロック）のインスタンスオブジェクト。 |
| node | Node / None | このピンが結合されている Node オブジェクトへの参照。初期状態は None で、Node に接続を登録した後、`create_net()` などのネット解決時に対象の Node が割り当てられます。未接続の場合はオープンピン判定の対象となります。 |

#### 主要メソッド（Methods）

**__init__(self, name, number, parent=None)**  
ピンの初期化メソッド。ピンの名前（name）、端子番号（number）、および所属する親オブジェクト（parent）を設定します。

**__repr__(self)**  
オブジェクトの文字列表現。自身が割り当てられている Node の最終的なSPICEネット名（NetName）を返します。これにより、ネットリスト生成時にノード名が透過的に埋め込まれます。

#### コード上の記述例

```python
# 1. 部品内部でのピン生成例（親オブジェクト内で定義）
class R(Part):
    # 名前とピン番号を割り当て
    p1 = Pin('1', 1)
    p2 = Pin('2', 2)

# 2. ノードを経由したピンの接続例（タプルで束ねてnodeに渡す）
# pinが直接繋がるのではなく、ネット解決時に各pinへNodeが割り当てられる
Node(self, (r1.p1, c1.p1), 'NIN')
Node(self, (r1.p2, c1.p2), 'NOUT')
```

### クラスリファレンス：Node

#### 概要 (Overview)

**Node（ノード / 節点）**は、NASUにおける回路接続の核心を担う**接続管理オブジェクト**です。複数の Pin（部品端子）同士、Pin と Node、あるいは Node 同士を結びつけ、SPICEネットリストにおける「ネット（配線）」を表現します。

従来のSPICE記述では「部品に対してネット名を割り当てる」という部品主体の形式でしたが、NASUでは「Node オブジェクトに対してピンをグループ化して渡す」ことで部品定義と配線を完全に分離しています。グループ化はPythonの
タプルという形式を利用しています。

##### NASUにおける Node の特長

* **中間配線名の自動隠蔽・自動採番:** 回路内部の重要でない接続点（N1, N2 など）は、名前を指定しなければ自動的に採番（例: n01, n02...）されるため、不要な配線名をコード上から隠ぺいできます。これによって
設計者が都度全てのノード名を考える必要が無く、コードの再利用性を向上できます。
また、設計者にとって重要なノード、そうではないノードを区別でき、可読性を高めます。
シミュレーション結果から波形表示したいノードについては名前を指定したほうが見つけやすいです。
Topで名前を付けると、そのままの名前になりますが、Block内で名前を付けると階層情報が付加されます。

* **別名接続:** NASUの Node は、異なる Node オブジェクト同士を結合（マージ）することが可能です。

* **再帰的ツリー解決 (restruct / assign_net_name):** 回路ツリーを自動走査し、最終的に同一の電気的節点に属するすべての Pin に対して一貫したSPICEネット名（resolved_name）を割り当てます。

#### 属性（Properties / Attributes）

| 属性名 (Attribute) | 型 (Type) | 説明   |
| :---- | :---- | :---- |
| name | str | ノードの登録識別名。ユーザー指定名（例: 'NIN', 'VOUT', '0'）または自動生成名（例: 'n01'）。 |
| resolved_name | str | 名前解決後にSPICEネットリストへ出力されるネット名。 |
| pin_list | set | このノードに直接結合されている Pin や他 Node オブジェクトの集合（重複を防ぐため set 型で保持）。 |

#### 主要メソッド（Methods）

* **__init__(self, parent, connections, name='Auto')** :  
   ノードの初期化メソッド。所属する親（parent: Block や Top）、接続対象のピン/ノードのタプル（connections）、およびノード名（name）を受け取ります。

  * name='0' の場合：GND（グランド）として特殊処理され、SPICEの絶対グランド '0' に固定されます。

  * name='Auto' の場合：親ブロック内でユニークな n01, n02 などの自動採番名を割り当てます。

* **ic(self, value)**  
   ノードの初期電圧を指定します。NgspiceとLTspiceでは、ネット名を解決した後、`.ic V(解決済みネット名)=値` として出力されます。階層内のノードにも指定でき、同一ネットに異なる値を指定した場合は警告のうえ一つの値が選択されます。`add_list()` などによる同一ネットへの `.ic` 直接指定との重複は避けてください。解析開始時の扱いはシミュレータと過渡解析の `uic` 指定に依存します。

* **__repr__(self)**  
   オブジェクトの文字列表現として、名前解決済みの resolved_name（未解決時は name）を返します。これにより、SPICEコマンド（v(n1) 等）へ展開できます。

#### コード上の記述例

```python
# 1. 自動採番ノード（中間配線名を意識しない記述）
# r1.m と l1.p を結ぶノードが自動生成され、名前は自動的に「n01」などになる
Node(self, (r1.m, l1.p))

# 2. 明示的な名前付きノード（外部観測用・重要ネット）
# 入出力など、波形観測や接続で重要なノードには明示的に名前を指定
Node(self, (vin.p, r1.p), 'NIN')
Node(self, (c1.m, r2.m), 'NOUT')

# 3. グランド（GND）ノードへの接続
# '0' を渡すと、SPICE上の絶対グランド '0' に結合される
Node(self, (vin.m, r2.m), '0')

# 4. 複数ピンおよびノード同士の結合
# タプルで括ることで、一箇所に多数のピンが集約されている「集合感」を表現できる
n_int = Node(self, (c1.m, c2.m), 'INT')
Node(self, (n_int, r3.p)) # 既存ノードにさらに別素子を接続

# 5. ノードに初期値を与える
n_bias = Node(self, (c1.p, r1.p))
n_bias.ic(1.5) # ノードに初期値を与える。
```

#### コード上の記述例(間違えやすい例)

以下の例は間違いやすい記述例となります。

**ノード名の文字列を connections のタプルに入れない**

node_name1を接続するために以下のような記述をするとエラーになります。
```python
Node(self, (u1.p1, r1.p), 'node_name1')
Node(self, (u2.p1, r2.p, 'node_name1')) # NG: 文字列はNodeではなく接続対象として扱われる
```

この誤記はNodeの生成時には検査されず、`create_net()` などのネット解決時にエラーになります。文字列はNodeとして扱われ、名前の代わりにはなりません。ノード名は第3引数に指定し、Nodeを再利用する場合はNodeオブジェクトを変数に代入して接続します。
```python
node_name1 = Node(self, (u1.p1, r1.p), 'node_name1')
Node(self, (u2.p1, r2.p, node_name1)) # OK
```

また、SPICEではネット名「0」がGNDを表現していますが、Nodeのタプルには入れられません。
```python
Node(self, (u1.p8, r1.m, '0')) # NG: 文字列はNodeではなく接続対象として扱われる
```

SPICEのネット0の接続も、このように記述します。
```python
Node(self, (u1.p8, r1.m), '0') # これでGNDに接続される。

gnd = Node(self, (), '0') #これで一度gnd変数にGNDノードを定義して再利用する
#以降のソースでは自由にgndノードに接続できる。
Node(self, (gnd, u2.p8, r2.m))
Node(self, (gnd, u3.p8, q1.e, c1.m))
```

### クラスリファレンス：Part

#### 概要 (Overview)

**Part（パーツ / 部品）**は、NASUの回路記述において**抵抗、コンデンサ、トランジスタ、電源などの基本素子（受動素子・能動素子）、SPICEモデル、またはサブサーキットモデル**を表します。

Partは、外部と接続するためのPinを持つ部品です。Nodeを介して他の部品やBlockと接続し、内部に別の部品やBlockは持ちません。

#### 属性（Properties / Attributes）

| 属性名 (Attribute) | 型 (Type) | 説明   |
| :---- | :---- | :---- |
| prefix | str | SPICEネットリスト出力時の素子指定接頭辞（例: 抵抗は 'R', コンデンサは 'C', トランジスタは 'Q', 電源は 'V'）。各派生クラスで定義されます。 |
| refdes | str | 部品の参照名。未指定の場合は親回路内で接頭辞ごとに自動採番されます（例: R01, C01）。 |
| pins | dict | 部品が保持する Pin オブジェクトの辞書（キー: ピン番号/名前, 値: Pin インスタンス）。 |
| value | str | SPICEサブサーキットなどの呼び出し値。SPICEパラメータ処理に対応するPartでは、クラス宣言に既定値を指定できます。 |
| params | list | Partの model(parameters) が保持するパラメータ。 |

#### 主要メソッド（Methods）

* **__init__(self, parent, parameters=(), refdes='Auto')**  
   Partの初期化メソッド。親階層（parent）、パラメータ（定数やモデル名）、および参照名（refdes）を受け取り、自動採番やピンの割り当てを行った後に model(parameters) を呼び出します。SpicePartMixin の初期化処理が使われる部品では、引数名は value です。

* **model(self, parameters)**  
   渡された引数（定数やオプション等）を解析し、内部の params 属性に格納するメソッド。派生クラスでオーバーライドして特定のパラメータ構文に対応させることが可能です。

* **text(self)**  
   SPICEネットリスト生成時に、ピン名に続く「値」や「モデルパラメータ」部分の文字列（例: '1.0ohm', '2SC1815'）をフォーマットして生成するメソッド。

#### コンストラクタ記述例

コンストラクタ記述は以下のようなルールになります。

```python
part = Part(parent, parameters=(), refdes='Auto')
```

NASUでは、第1引数に親オブジェクトを指定します。回路を記述するメソッド内では、通常そのオブジェクトとして `self` を渡します。

第2引数は `parameters`、第3引数は `refdes` です。第2引数は省略でき、複数のパラメータを渡す場合はタプルまたはリストで指定します。SPICEサブサーキットを呼び出すカスタムPartでは、パラメータ指定が不要ならクラス宣言に `value='サブサーキット名'` を設定し、インスタンス生成時に第2引数を省略できます。パラメータを渡す場合は、第2引数にサブサーキット名とパラメータをまとめて指定します。通常のバックエンド部品では、次のように値と参照名を指定できます。

```python
R(self)
R(self, '10k')
R(self, '10k', 'R1')
R(self, refdes='R1')
```

#### 参照名（refdes）の自動採番と手動指定

`refdes`を省略するか、`'Auto'`、`'AUTO'`、`'auto'`など大文字小文字を変えて指定すると、自動採番されます。番号は親回路内で部品の接頭辞ごとに管理されるため、抵抗とコンデンサはそれぞれ `R01`、`C01` から始まります。

```python
r1 = R(self, '1k')                 # R01
c1 = C(self, '1u')                 # C01
r2 = R(self, '2k', refdes='AUTO')  # R02
```

手動refdesに数字だけを文字列で指定すると、その部品の接頭辞が先頭に補われます。数字部分は数値として扱われるため、先行するゼロの有無にかかわらず同じ番号として認識され、自動採番では使用済み番号が飛ばされます。手動で指定したrefdesの表記は変更されません。

```python
r1 = R(self, '1k', '1')   # refdesはR1。番号1を予約
r2 = R(self, '2k')       # refdesはR02
r3 = R(self, '3k', 'R05')  # refdesはR05。番号5を予約
r4 = R(self, '4k')       # refdesはR03
```

自動採番ですでに使われている番号を、後から同じ接頭辞の手動refdesに指定すると、警告が表示され、手動refdesの末尾に `M` が追加されます。既存の部品のrefdesは変わりません。

```python
r1 = R(self, '1k')          # R01
r2 = R(self, '2k', 'R001')  # 警告が表示され、R001M
```

`refdes`は文字列で指定してください。たとえば整数 `2` を渡すのではなく、文字列 `'2'` を渡します。

```python
R(self, '4k', '2')  # 正しい: refdesはR2
# R(self, '4k', 2)  # 誤り: refdesには文字列を指定
```

#### コード上の記述例

```python
from nasu.core import Part, Pin, Node
from nasu.ngspice import Ngspice, C


class UserResistor(Part):
    prefix = 'R'
    p = Pin('1', 1)
    m = Pin('2', 2)

class RCTest(Ngspice):
    def circuit(self):
        r1 = UserResistor(self, '10k', 'R1')
        c1 = C(self, '100p', 'C1')

        Node(self, (r1.p,), 'IN')
        Node(self, (r1.m, c1.p), 'OUT')
        Node(self, (c1.m,), '0')
```

### クラスリファレンス：Block

#### 概要 (Overview)

Block（ブロック / 回路ブロック）は、複数の部品や接続をまとめ、再利用可能な回路単位として表すクラスです。

Blockの内部に複数のPartや下位Block、およびそれらを結ぶNodeを配置できます。外部接続用のPinを定義すると、複合的な回路（フィルタ、アンプ、サブサーキット等）を1つの部品のように再利用できます。

#### 属性（Properties / Attributes）

| 属性名 (Attribute) | 型 (Type) | 説明 |
| :---- | :---- | :---- |
| prefix | str | SPICEネットリスト出力時の素子識別接頭辞（デフォルトは 'X'。サブサーキット呼び出しに相当）。 |
| refdes | str | ブロックの参照名。未指定の場合は接頭辞と連番（例: X01, X02）で自動採番されます。 |
| pins | dict | 外部接続用ピンの辞書（キー: ピン番号/名前, 値: Pin インスタンス）。 |
| parts | dict | ブロック内部に含まれる子部品（Part または子 Block）の辞書。 |
| nodes | dict | ブロック内部で生成されたノード（Node）の辞書。 |

#### 主要メソッド（Methods）

* **__init__(self, parent, parameters=(), refdes='Auto') :** ブロックの初期化。親（parent）、構築用パラメータ（parameters）、参照名（refdes）を受け取り、外部ピンの割り当て後に circuit(parameters) を呼び出します。

* **assign_pin(self, parameters) :**  クラス変数として宣言された Pin テンプレートを走査し、インスタンスごとに独立した Pin オブジェクトを作成して Pins 辞書に登録します。

* **circuit(self, parameters) :** 内部の素子配置やノード接続を記述するユーザー定義メソッド（派生クラスでオーバーライドして実装）。

* **add_model(self, model_name, model_type, parameters) :** このBlockにデバイスモデルを登録します。`model_name` はモデル名、`model_type` はSPICEモデル種別（例: `'NMOS'`）、`parameters` はモデルパラメータの辞書です。登録したモデルは、ネットリスト生成時に `.model` 文として出力されます。Block内で定義したモデルも、階層のネットリスト生成時に収集されます。

* **show_parts(self, parent_number='') :** 内部に含まれる Part や子 Block を再帰的に走査し、SPICEネットリスト形式のテキスト行リストとモデル定義文を生成・返却します。未接続ピンの検出（OPEN 処理）も行います。

* **create_net(self, parent_number='') :** 内部ノード構造の再構成とネット名の決定を統括して行います。

#### コード上の記述例

```python
from nasu.core import Block, Node, Pin
from nasu.ngspice import Ngspice, R, C, VSRC


class RCFilter(Block):
    inp = Pin('IN', 1)
    out = Pin('OUT', 2)
    gnd = Pin('GND', 3)

    def circuit(self, parameters):
        r1 = R(self, '1k', refdes='R1')
        c1 = C(self, '1u', refdes='C1')

        Node(self, (self.inp, r1.p), 'IN')
        Node(self, (r1.m, c1.p, self.out), 'OUT')
        Node(self, (self.gnd, c1.m), '0')


class TestCircuit(Ngspice):
    name = 'hierarchical_rc'

    def circuit(self):
        filter1 = RCFilter(self, refdes='FILTER')
        vin = VSRC(self, '1.0V', refdes='VIN')
        rl = R(self, '10k', refdes='RL')

        Node(self, (vin.p, filter1.inp), 'IN')
        Node(self, (filter1.out, rl.p), 'OUT')
        Node(self, (vin.m, filter1.gnd, rl.m), '0')


if __name__ == '__main__':
    top = TestCircuit()
    netlist = top.create_netlist()
```

Block内で使用するデバイスモデルは、`circuit()` 内から次のように登録できます。

```python
class NMOSBlock(Block):
    def circuit(self, parameters):
        self.add_model(
            'nmos_std',
            'NMOS',
            {'LEVEL': 1, 'VTO': 0.7, 'KP': '120u'},
        )
```

### クラスリファレンス：Top

#### 概要 (Overview)

Top（最上位階層）は、NASUでシミュレーションする**回路全体を表すオブジェクト**です。回路の部品やBlock、Nodeを配置し、外部接続用のPinは持ちません。

通常はNgspice、LTspice、Pspiceなどのバックエンドを使って回路を記述します。Topは回路記述の起点となり、シミュレーション命令（.AC, .DC, .TRAN など）の登録や、SPICEバックエンドへ渡すネットリストの出力を行います。

#### 属性（Properties / Attributes）

| 属性名 (Attribute) | 型 (Type) | 説明 |
| :---- | :---- | :---- |
| **simulation** | list | シミュレーションの解析制御コマンド（.AC, .DC, .TRAN など）を格納するリスト。 |
| **models** | list | 最上位回路全体で使用されるデバイスモデル（.model）のインスタンス保持用リスト。 |
| **parts** | dict | 最上位階層に直下に配置されたすべての Part および Block インスタンスを保持する辞書。 |
| **nodes** | dict | 最上位階層に存在するすべての Node（接点）を保持する辞書。 |
| **netlist** | dict | 回路全体のツリー解決（create_net）後に生成される最終的なネット接続オブジェクトの辞書。 |

#### 主要メソッド（Methods）

* **__init__(self)** 最上位回路の初期化処理。親オブジェクト（parent）を持たず、各種内部辞書や Simulation リストを初期化した後、circuit() メソッドを呼び出して回路記述を読み込みます。  

* **circuit(self)** 最上位階層の回路コンポーネント配置や配線（Node 接続）、およびシミュレーション設定を記述するユーザー定義メソッド（派生クラスでオーバーライドして実装）。  

* **add_model(self, model_name, model_type, parameters)** `Top` は `Block` を継承しているため、Blockの `add_model` を利用できます。引数と使用方法は「クラスリファレンス：Block」の `add_model` を参照してください。

* **add_list(self, value)** SPICE実行用の制御コマンド文（文字列）を Simulation リストへ追加します。  

* **show_simulation_setting(self)** 登録されているシミュレーション設定リスト（Simulation）を返します。  

* **show_title(self)** クラスのドキュメンテーション文字列（__doc__）を読み込み、SPICEネットリストの先頭に出力されるタイトル行コメントをフォーマットして生成します。

#### コード上の記述例

```python
from nasu.core import Node
from nasu.ngspice import Ngspice, VSRC, R, C

# 1. topCircuit (ngspice) を継承した最上位回路の作成
class MyTopCircuit(Ngspice):
    """
    My First Filter Simulation Top Circuit
    """
    def circuit(self):
        # 電源および構成素子の配置
        vin = VSRC(self, ('DC=0 AC=1'), 'VIN')
        r1  = R(self, ('1k'), 'R1')
        c1  = C(self, ('100p'), 'C1')

        # ノード接続の記述
        Node(self, (vin.p, r1.p), 'IN')
        Node(self, (r1.m, c1.p), 'OUT')
        Node(self, (vin.m, c1.m), '0') # 絶対グランド '0'

# 2. 回路のインスタンス化と実行
if __name__ == '__main__':
    top = MyTopCircuit()
    top.create_net()        # ネット解決処理
    top.ac('DEC', 10, 10, '100Meg') # SPICEネットリスト生成＆シミュレーション実行
```

これにて、NASUの標準構成クラス（Pin, Node, Part, Block, Top）すべての詳細リファレンスが揃いました。今後のドキュメント管理やマニュアル作成にご活用ください。

## 関数リファレンス

* **NC:** 回路で使用しないPinを未接続として明示する関数

### 関数リファレンス：NC

#### 概要

**NC（No Connect）**は、回路で使用しないPinをNCとして明示する関数です。NC宣言済みのPinをNodeへ追加すると、そのNode生成時に `RuntimeError` が発生します。Nodeに接続した後でNC宣言した場合は、NC宣言時点ではなく、ネットリスト生成時のチェックで `RuntimeError` になります。

#### 書式

```python
NC(*pins, r=None)
```

* `pins`：NCにするPinを1つ以上指定します。リストやタプルにまとめて渡すこともできます。
* `r`：NC Pin用に生成する高抵抗のプルダウン抵抗値を指定します。省略時の既定値は `1G` です。

#### 記述例

```python
from nasu.core import NC

# Pinを個別に指定
NC(u1.p1)

# 複数Pinをまとめて指定
NC(u1.p2, u1.p3, r='100G')

# リストやタプルにまとめて指定
NC((u1.p4, u1.p5))
```

`NC` はPinに未接続状態を設定するもので、Node接続の代わりにはなりません。NC宣言したPinをNodeに含めないでください。

NgspiceとLTspiceのネットリストでは、NC宣言されたPinに対してNC用ノードとグランドの間に高抵抗のダミー抵抗が出力されます。したがって、シミュレーション上で理想的な開放端になるわけではありません。`r` はその抵抗値を変えるための引数です。別のバックエンドを使う場合は、そのバックエンドがNC用抵抗をどのように出力するか確認してください。

#### 記述禁止例

```python

NC(u1.p1)
Node(self, (u2.p1, u1.p1)) # Node生成時にRuntimeError

Node(self, (u3.p1, u4.p1))
NC(u3.p1) # NC宣言はできるが、ネットリスト生成時にRuntimeError
```

## 拡張機能リファレンス

### 回路レポートの生成（generate_report）

Topの `generate_report()` は、回路階層や部品、ネット接続、シミュレーション指示などをまとめたMarkdownレポートとJSON回路マップを生成します。回路構成の確認や、ネット接続・ソース位置の追跡に利用できます。シミュレーションは実行しません。

#### 書式

```python
top.generate_report(
    md_path='circuit_report.md',
    json_path='circuit_map.json',
)
```

* `md_path`：Markdownレポートの出力先。省略時は `circuit_report.md` です。
* `json_path`：JSON回路マップの出力先。省略時は `circuit_map.json` です。
* 戻り値：ありません。指定した2つのファイルを生成します。

Markdownレポートには回路階層、SPICEコマンド、階層ごとの部品とネット、ネットの接続先などが含まれます。JSON回路マップには同様の情報に加え、取得可能なソースファイル名や行番号が含まれます。オープンピンがある場合は、自動的に `OPEN` ネットへ割り当てられ、レポートの状態に警告が表示されます。

```python
top = MyTopCircuit()
top.generate_report()  # 既定名でMarkdownレポートとJSON回路マップを生成
```
