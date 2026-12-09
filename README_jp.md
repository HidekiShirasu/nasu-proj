# NASU (Netlist Automation for Schematics-agnostic Unification) 🍆

**グラフィカルな回路図ツールから解放された、Pythonによるプログラマブルなアナログ回路設計フレームワークです。**

`NASU`はPythonのオブジェクト指向機能を活用し、従来の視覚的な回路図入力を、再利用性と保守性に優れた明快なコードに置き換えます。`ngspice`と`LTspice`向けのSPICEネットリストや、PCBレイアウト向けの`KiCad`ネットリストの生成を自動化します。また、シミュレータを自動検出し、OSごとの差異を吸収してシミュレーションを実行できます（`v0.1.0+`）。

---

## 🌟 名前の由来

* **N** : Netlist（ネットリスト）
* **A** : Automation（自動化）
* **S** : Schematics-agnostic（回路図ツールに依存しない）
* **U** : Unification（複数シミュレータ向け出力の統合）

> **背景:** アナログ回路設計は長年グラフィカルな回路図エディタに依存してきましたが、ツール間の互換性が不足しています。設計者は異なるソフトウェアの習得や部品シンボルライブラリの移行に多くの時間を費やします。NASUは設計を特定の回路図エディタから切り離し、コードによって出力形式を統一することで、この課題に取り組みます。

---

## 💡 基本理念と特徴

1. **部品と接続の完全な分離**
   * 部品中心のSPICE構文（例: `R1 NIN N1 10`）から脱却します。
   * **Node**（ノード）の概念を導入し、部品のインスタンス化とネット接続を分離します。`N1`、`N2`などの中間ネット名は自動生成され、利用者からは隠されるため、コードを整理できます。

2. **Pythonの柔軟性による高い再利用性**
   * クラス継承（`Block`、`Top`）を活用し、直感的な階層モデリングを実現します。
   * 単純なループやPythonの標準的な演算を使って、パラメータスイープ、複数チャンネルの複製、テンプレートのカスタマイズができます。

3. **バックエンドに依存しない出力（マルチバックエンド）**
   * 1つのPythonスクリプトから、`ngspice`、`LTspice`、または`KiCad`向けのネットリストを生成できます。

4. **シミュレータの自動検出**
   * Windows、macOS、Linuxで`ngspice`と`LTspice`を自動検出します（LinuxでのWine経由のLTspiceを含む）。環境変数（`NASU_NGSPICE_CMD`、`NASU_LTSPICE_CMD`）や呼び出しごとの`executable`引数による明示指定にも対応しています。
   * シミュレータの利用可否とパスを確認する診断モジュール`nasu.doctor`（`python -m nasu.doctor`）を提供します。

---

## 🚀 クイックスタート

1. **クローンして仮想環境を作成します。**

   ```bash
   git clone https://github.com/HidekiShirasu/nasu-proj.git
   cd nasu-proj
   python3 -m venv .venv
   # Windows (PowerShell): .\.venv\Scripts\Activate.ps1
   # macOS / Linux:        source .venv/bin/activate
   ```

2. **`nasu-proj`ディストリビューションをインストールします。**

   ```bash
   python -m pip install --upgrade pip
   python -m pip install -e .
   ```

配布名（ディストリビューション名）は`nasu-proj`ですが、Pythonコードから読み込むパッケージ名は`nasu`です（例: `import nasu.core`）。

3. **シミュレータの検出状況を確認します。**

   ```bash
   python -m nasu.doctor
   ```

詳しいインストール手順、シミュレータのパス設定、トラブルシューティングについては、[SETUP_jp.md](SETUP_jp.md)を参照してください。

---

## 🛠 ディレクトリ構成

```text
nasu-proj/
├── nasu/                    # NASUのコアパッケージ（core.py、ngspice.py、ltspice.py、doctor.pyなど）
├── examples/                # サンプル回路定義スクリプト
├── docs/                    # ユーザーマニュアルとコーディングガイドライン
├── pyproject.toml           # パッケージ情報、オプション依存関係、ビルド設定
├── requirements.txt         # 必須のサードパーティ製ランタイム依存関係がないことを記載
├── .gitignore               # 生成ファイル、キャッシュ、仮想環境、ローカル設定をGitの追跡対象から除外
├── SETUP.md                 # セットアップ・インストールガイド（英語）
├── SETUP_jp.md              # セットアップ・インストールガイド（日本語）
├── README.md                # プロジェクトの説明（英語）
├── README_jp.md             # プロジェクトの説明（日本語）
└── nasu_llm_context.txt     # 生成AI入力用のNASUのマニュアル・ソースコード・サンプル
```

`requirements.txt`には、NASUに必須のサードパーティ製ランタイム依存関係がないことを記載しています。オプションの依存関係は`pyproject.toml`で定義しています。インストール方法は[SETUP_jp.md](SETUP_jp.md)を参照してください。`.gitignore`は、シミュレータの生成出力、Pythonのキャッシュ、仮想環境、ビルド成果物、`.env`などのローカル設定ファイルをGitの追跡対象から除外します。

---

## 生成AIの利用について

このプロジェクトのコードおよびマニュアルの作成には、生成AIを活用しています。生成されたコードは、作者が検証・テストを行っています。

また、生成AIを使ってNASU向けの回路記述コードを作成できます。`nasu_llm_context.txt`を参照資料として生成AIに渡し、作りたい回路を指示すると、NASU向けコードの生成を支援できます。
（外部の生成AIサービスを利用する場合は、機密性のある設計情報を入力しないでください。また、生成されたコードは、必要に応じてシミュレーションや動作確認を行ってください。）


---

## ライセンスとサードパーティソフトウェア

NASUは[MITライセンス](LICENSE)の下で提供されています。

NASUはユーザー環境に別途インストールされた外部シミュレータを呼び出すラッパーです。シミュレータの実行ファイル、メーカー製SPICEモデルライブラリ、およびKiCad本体は同梱・再配布していません。ngspice、LTspice、KiCadはそれぞれ独立したソフトウェアであり、各配布元のライセンス条項が適用されます。

* [ngspiceのライセンス情報](https://github.com/ngspice/ngspice/blob/master/COPYING)
* [LTspiceのライセンス契約](https://ltspicehelpmanual.azurewebsites.net/licenseagreementdisclaimer.htm?agt=index)
* [KiCadのライセンス情報](https://www.kicad.org/about/licenses/)

※ LTspiceはAnalog Devices, Inc.の登録商標です。本プロジェクトは独立したオープンソースツールであり、Analog Devices社、KiCad開発チーム、およびngspice開発チームとは関係ありません。
