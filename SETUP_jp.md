# nasu セットアップ・インストールマニュアル

本書は、Python ベースの回路設計・シミュレーションフレームワーク **`nasu`** を新規環境へ導入し、外部 SPICE シミュレータ（**ngspice** / **LTspice**）と連携してダイレクトにシミュレーションを実行するためのセットアップ手順書です。

GitHubリポジトリ名は`nasu-proj`です。配布名（ディストリビューション名）も`nasu-proj`ですが、Pythonコードから読み込むパッケージ名は`nasu`です（例: `import nasu.core`）。

---

## 1. 動作要件

* **OS:** Windows 10/11、macOS、Linux
* **Python:** Python 3.10 以降（`nasu` 本体にサードパーティ製の必須実行時依存パッケージはありません）
* **外部シミュレータ（シミュレーション実行時に必要）:**
  * **ngspice** および／または **LTspice**
  * ※ ネットリストの生成やドライラン（`dry_run=True`）のみを行う場合は、シミュレータ未導入の環境でも動作します。

---

## 2. `nasu` のインストール

### 2.1 リポジトリの取得と仮想環境（`venv`）の作成

GitHub からリポジトリをクローンし、専用の Python 仮想環境を作成して有効化します。

```bash
git clone https://github.com/HidekiShirasu/nasu-proj.git
cd nasu-proj
```

**Windows (PowerShell) の場合:**
```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
```
> **注意:** PowerShell でスクリプト実行が制限されている場合は、事前に `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` を実行してください。

**macOS / Linux の場合:**
```bash
python3.10 -m venv .venv
source .venv/bin/activate
```

仮想環境が有効化されると、ターミナルのプロンプト先頭に `(.venv)` と表示されます。

### 2.2 パッケージのインストール

仮想環境を有効化した状態で、配布名（ディストリビューション名）`nasu-proj` のパッケージをインストールします。インストール後、Pythonコードでは `nasu` として読み込みます。

* **標準インストール（ライブラリとして利用する場合）:**
  ```bash
  python -m pip install --upgrade pip
  python -m pip install .
  ```

* **編集可能モード（ソースコードの改変や別フォルダからの開発利用を行う場合）:**
  ```bash
  python -m pip install --upgrade pip
  python -m pip install -e .
  ```
  > **別フォルダで回路設計を行う場合:** 自身の回路解析用プロジェクトフォルダで仮想環境を作成し、`python -m pip install -e /path/to/nasu-proj` を実行すると、`nasu` 本体の更新を即座に反映しながら運用できます。

### 2.3 インポート確認

以下のコマンドを実行し、エラーが出ずに終了することを確認します。

```bash
python -c "import nasu.core, nasu.ngspice, nasu.ltspice; print('nasu import OK')"
```

---

## 3. シミュレータの自動リンクと診断（`nasu.doctor`）

`nasu` は OS ごとの標準インストールパスおよび `PATH` 環境変数を自動的に探索します。シミュレータが標準の場所にインストールされていれば、**パス設定を行わずにそのまま実行可能**です。

### 3.1 自動検出される標準パス一覧

| OS | LTspice の探索候補 | ngspice の探索候補 |
| :--- | :--- | :--- |
| **Windows** | ・`PATH` 上の `ltspice` / `LTspice.exe` / `XVIIx64.exe`<br>・`%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe`<br>・`%ProgramFiles%\ADI\LTspice\LTspice.exe`<br>・`%ProgramFiles%\LTC\LTspiceXVII\XVIIx64.exe` | ・`PATH` 上の `ngspice` / `ngspice_con.exe` / `ngspice.exe`<br>・`C:\Spice64\bin\ngspice_con.exe`<br>・`C:\Program Files\ngspice\bin\ngspice_con.exe` |
| **macOS** | ・`PATH` 上のコマンド<br>・`/Applications/LTspice.app/Contents/MacOS/LTspice` | ・`PATH` 上のコマンド<br>・`/opt/homebrew/bin/ngspice`<br>・`/usr/local/bin/ngspice` |
| **Linux** | ・`PATH` 上のコマンド<br>・Wine 導入時の `~/.wine/drive_c/Program Files/ADI/LTspice/LTspice.exe` | ・`PATH` 上のコマンド<br>・`/usr/bin/ngspice`<br>・`/usr/local/bin/ngspice` |

### 3.2 診断コマンドによるリンク確認

付属の診断 CLI（`nasu.doctor`）を実行し、シミュレータが認識されているか確認します。

```bash
python -m nasu.doctor
```

* **`AVAILABLE` と表示された場合:** シミュレータとのリンクは完了しています。**4章をスキップして 5章へ進んでください。**
* **`NOT_FOUND` と表示された場合:** 標準パス以外にインストールされているため、4章の手順でパスを指定してください。
* **`MISCONFIGURED` と表示された場合:** 環境変数や指定パスに存在しないファイル・構文エラーが設定されています。4章を確認のうえ設定を修正してください。

> **CI / 自動化向けの終了コード:**
> `python -m nasu.doctor --require all`（または `any` / `ltspice` / `ngspice`）を指定すると、条件を満たす場合に終了コード `0`、未検出時に `1`、設定不正時に `2` を返します。

---

## 4. カスタムパスに配置した場合のリンク設定

ZIP 版の展開やカスタムフォルダへのインストールにより `nasu.doctor` で `NOT_FOUND` となる場合は、以下のいずれかの方法で実行ファイルを指定します。

### 方法 A：環境変数で指定する（推奨）

`nasu` は以下の優先順位で実行コマンドを解決します。

1. メソッド引数の `executable=...`
2. 環境変数 `NASU_NGSPICE_CMD` / `NASU_LTSPICE_CMD`
3. OS の `PATH`
4. OS 標準インストールパス

従来の `NGSPICE_COMMAND` / `LTSPICE_COMMAND` は使用されません。対応する `NASU_*_CMD` に設定を移行してください。

#### Windows (PowerShell) の設定例
仮想環境の `.venv\Scripts\Activate.ps1` の末尾に追記しておくと、仮想環境を有効化するたびに自動設定されます。

```powershell
# ngspice（バッチ実行にはコンソール版の ngspice_con.exe を推奨）
$env:NASU_NGSPICE_CMD = "C:\ngspice-47_64\Spice64\bin\ngspice_con.exe"

# Windows 版 ngspice で初期化ファイルエラーが出る場合のみ設定
$env:NGSPICE_PATH = "C:\ngspice-47_64\Spice64\share\ngspice"

# LTspice
$env:NASU_LTSPICE_CMD = '"C:\Program Files\ADI\LTspice\LTspice.exe"'
```

#### macOS / Linux の設定例
仮想環境の `.venv/bin/activate` またはシェルの設定ファイル（`~/.bashrc` / `~/.zshrc`）に追記します。

```bash
# ngspice
export NASU_NGSPICE_CMD="/opt/custom/bin/ngspice"

# LTspice（Linux で .exe を指定した場合、PATH 上の wine が自動的に補完されます）
export NASU_LTSPICE_CMD="/opt/custom/LTspice.exe"
```

設定後、再度 `python -m nasu.doctor` を実行し、対象シミュレータが `AVAILABLE` になることを確認してください。

### 方法 B：Python コード内で直接指定する

環境変数を変更せず、特定のスクリプト内だけでバイナリを指定する場合は、`executable` 引数を渡します。

```python
res = tb.tran("10u", "5m", executable=r"C:\ngspice-47_64\Spice64\bin\ngspice_con.exe")
```

---

## 5. 初回動作確認とダイレクト実行

セットアップ完了後、以下のテストスクリプトを任意の作業フォルダに保存して実行します。

### 5.1 サンプルスクリプト（`test_rc_lpf.py`）

```python
from nasu.core import Node
from nasu.ngspice import Ngspice, R, C, VSRC


class RcLowPass(Ngspice):
    def circuit(self):
        # 1. 部品の定義（1kHz・1Vpp 正弦波、R=1kΩ、C=100nF）
        vin = VSRC(self, "SIN(0 0.5 1k)", "VIN")
        r1 = R(self, "1k", "R1")
        c1 = C(self, "100n", "C1")

        # 2. ノード接続
        Node(self, (vin.p, r1.p), "IN")
        Node(self, (r1.m, c1.p), "OUT")
        Node(self, (vin.m, c1.m), "0")


if __name__ == "__main__":
    tb = RcLowPass()
    tb.name = "rc_lpf"

    # 1. ドライラン（ネットリスト生成のみ行い、外部プロセスは起動しない）
    dry_res = tb.tran("10u", "5m", dry_run=True)
    assert dry_res.is_dry_run
    print("ドライラン成功: デッキ生成完了")

    # 2. シミュレーションのダイレクト実行
    res = tb.tran("10u", "5m")
    print("終了コード:", tb.last_result.returncode)
    print("生成RAWパス:", tb.last_result.raw_path)
```

### 5.2 実行と結果確認

```bash
python test_rc_lpf.py
```

以下のように表示され、作業ディレクトリ内に `rc_lpf_tran.cir`、`rc_lpf_tran.raw`、`rc_lpf_tran.log` が生成されていればセットアップはすべて完了です。

```text
ドライラン成功: デッキ生成完了
終了コード: 0
生成RAWパス: /path/to/your/dir/rc_lpf_tran.raw
```

> **LTspice を使用する場合:** `from nasu.ngspice import Ngspice, ...` を `from nasu.ltspice import LTspice, ...` に変更し、クラス継承を `class RcLowPass(LTspice):` とするだけで、同じ回路記述のまま LTspice でダイレクト実行できます。

---

## 6. トラブルシューティング

* **Q. `can't find the initialization file spinit.` と表示されて ngspice が異常終了する（Windows）**
  * **A.** ZIP 展開版などの Windows 用 ngspice では、初期化ファイル（`spinit`）の場所を見失うことがあります。展開先フォルダ内の `share\ngspice` ディレクトリを環境変数 `NGSPICE_PATH` に設定してください（4章の方法 A を参照）。
* **Q. `SimulatorConfigError` が発生する**
  * **A.** 明示指定または環境変数（`NASU_*_CMD` / `*_COMMAND`）に指定されたパスが存在しないか、実行権限がありません。`nasu` は不正な設定を検知した際、別のインストール先へ勝手にフォールバックせずエラーとして通知します。環境変数のタイポや古いパスが残っていないか確認してください。

