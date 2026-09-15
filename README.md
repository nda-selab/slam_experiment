# slam_experiment

センサ処理，SLAM，slam_logger，rosbag再生を順次起動し，指定した成功試行数に達するまで同一条件の実験を自動反復するROS1向け実験制御ツールである．各試行のログと実行情報を保存する．

---

## Environment

| Item | Details |
|---|---|
| OS | Ubuntu 20.04 LTS |
| ROS | ROS Noetic |
| Python | Python 3.8 |
| Language | Python |

---

## Dependencies

| Dependency | Version / Requirement | Purpose |
|---|---|---|
| ROS | Noetic | `roscore`，`rosparam`，`roslaunch`，`rosbag`の実行 |
| Python | 3.8 | 実験制御スクリプトの実行 |
| `PyYAML` | バージョン指定なし | YAML設定の読込と実行情報の保存 |
| SLAMパッケージ | 付属設定ではFAST-LIO2またはNV-LIOM | 自己位置推定と地図生成 |
| センサ処理パッケージ | 付属設定では`velodyne_bag_tools` | bagデータをSLAM入力へ変換する処理の起動 |
| `psutil` | 任意 | loggerのリソース監視を有効にする場合 |
| `numpy`，`pandas`，`scipy`，`matplotlib` | 任意 | 保存済みCSVの解析・描画 |
| rosbagデータ | 各実験条件で指定するbagファイル | 実験入力の再生 |

`slam_logger`の本体と設定は本リポジトリに同梱する．SLAM，センサ処理，rosbagデータは外部で準備する．

---

## Overview

実験条件をYAMLで指定し，外部のROSプロセスの起動から結果回収までを自動化する．

主な機能：

- 共通設定と条件別設定を組み合わせた実験条件の管理
- センサ処理，SLAM，logger，rosbagの順次起動と状態監視
- 成功試行数と失敗回数に基づく反復制御
- プロセスログ，試行情報，logger出力の保存

---

## Installation

### 1. Clone Repository

```bash
git clone git@github.com:nda-selab/slam_experiment.git
cd slam_experiment
```

上記はSSHによる取得例であり，GitHubへのSSH認証が必要である．取得済みの場合は既存のリポジトリへ移動する．

### 2. Install Dependencies

ROS Noeticと外部のSLAM・センサ処理パッケージを準備する．loggerはROSの`rospy`と`nav_msgs`を使用する．Python依存の`PyYAML`は，実行に使用するPython環境へインストールする．

```bash
python3 -m pip install -r requirements.txt
```

- `-m pip`：指定したPythonのpipモジュールを実行
- `-r`：指定した依存ファイルを使用

リソース監視または保存済みCSVの解析・描画を使用する場合は，`python3 -m pip install -r requirements-logger-extras.txt`で任意依存も導入する．

本リポジトリにはROSパッケージのビルド定義はなく，スクリプトを直接実行する．外部ROSパッケージは各パッケージの手順に従ってビルドし，次の設定でsetupスクリプトのパスを指定する．

---

## Configuration

実行前に，条件別YAML内の次の項目を利用環境に合わせて変更する．

- `ros.setup_scripts`：ROSと各ワークスペースのsetupスクリプト
- `sensor.command`，`slam.command`，`logger.command`：起動コマンドと設定ファイルのパス
- `bag.command`：rosbagファイルのパスと再生オプション
- `experiment.result_root`：結果の保存先
- `config/logger/*.yaml`：記録するOdometryトピックと任意の監視設定

付属のloggerコマンドは`{repo_root}`で本リポジトリの絶対パスを参照し，`--output-dir {trial_dir}/data`で試行ごとの保存先を指定する．別途`slam_logger`を配置する必要はない．

コマンドは，引数ごとに要素を分けたYAMLリストで指定する．パスやコマンド引数では`~`と環境変数を展開できる．

### 実験条件

| 設定ファイル | データセット | SLAM | 再生開始位置 |
|---|---|---|---|
| [longcorridor_fastlio2.yaml](config/longcorridor_fastlio2.yaml) | Long Corridor | FAST-LIO2 | 先頭から130秒 |
| [longcorridor_nvliom.yaml](config/longcorridor_nvliom.yaml) | Long Corridor | NV-LIOM | 先頭から130秒 |
| [multifloor_fastlio2.yaml](config/multifloor_fastlio2.yaml) | Multi Floor | FAST-LIO2 | 先頭 |
| [multifloor_nvliom.yaml](config/multifloor_nvliom.yaml) | Multi Floor | NV-LIOM | 先頭 |

各条件は`common: common.yaml`で[共通設定](config/common.yaml)を読み込む．参照先は条件別YAMLのあるディレクトリを基準に解決し，同じ項目があれば条件別設定を優先して再帰的にマージする．

付属設定では成功目標は10回，`max_failures`は5，bag再生時間の上限はなしである．共通設定では起動後待機を各5秒，監視周期を0.5秒，bag終了後待機を2秒，SLAM停止後のlogger待機を0.5秒としている．設定項目の一覧は[config/README.md](config/README.md)を参照すること．

---

## Usage

以下のコマンドはリポジトリのルートで実行する．

### Dry Run

```bash
python3 scripts/run_experiment.py \
  --config config/longcorridor_fastlio2.yaml \
  --dry-run
```

- `--config`：実験条件を記述したYAMLファイルを指定（必須）
- `--dry-run`：実験用プロセスを起動せず，展開後のコマンドとROS設定を表示

**Dry Runでも結果ディレクトリ，`metadata.yaml`，`summary.csv`を作成する．** また，指定されたsetupスクリプトを実際に読み込むため，ROS環境が必要である．各試行は`status: success`，`reason: dry_run`として記録されるが，実験の成功を確認するものではない．

### Run

```bash
python3 scripts/run_experiment.py \
  --config config/longcorridor_fastlio2.yaml
```

成功試行の目標数を一時的に変更する場合：

```bash
python3 scripts/run_experiment.py \
  --config config/longcorridor_fastlio2.yaml \
  --repeat 3
```

- `--repeat 3`：YAMLの`experiment.required_successes`を上書きし，成功試行3回を目標に実行（正の整数のみ）

---

## Execution Flow

1. 設定を読み込み，結果保存先を作成し，`ros.setup_scripts`を順番に読み込む．2本目以降には`--extend`を付ける．
2. ROS masterを確認し，未起動なら`roscore`を起動する．`/use_sim_time`を設定する．付属設定では`true`とし，rosbagを`--clock`付きで再生する．
3. センサ処理 → SLAM → loggerの順に起動し，それぞれ指定時間だけプロセスの生存を確認してからrosbagを再生する．`sensor`は省略可能である．
4. プロセスの途中終了，rosbagの終了コード，再生時間上限を監視する．
5. bagを停止し，正常終了時は指定時間だけ残処理を待つ．その後，センサ処理 → SLAM → logger → 自分で起動したroscoreの順に停止する．SLAM停止後にはlogger用の待機時間を設ける．
6. 試行結果を記録して次の試行へ進む．loggerは各試行の`data/`へ直接保存する．

既存のROS masterは終了時に停止しない．プロセス停止はグループ単位で`SIGINT`を送り，終了しなければ`SIGTERM`，`SIGKILL`へ移行する．

### 成功・終了条件

- rosbagが終了コード0で終了し，監視中とbag終了後の待機中にセンサ処理・SLAM・loggerの終了を検出しなければ成功とする．**軌跡の精度や出力ファイルの有無・内容は検証しない．**
- 成功数が`required_successes`に達するか，失敗数が`max_failures`を超えるまで繰り返す．`max_failures: 5`では6回目の失敗で打ち切る．
- `experiment.max_bag_duration_s`はrosbag起動後の時間上限である．`null`では制限しない．
- 目標達成時の終了コードは`0`，反復終了時に未達成なら`1`である．

---

## Results

結果は`<result_root>/<experiment.name>/<YYYYMMDD_HHMMSS>/`に保存する．付属設定の`result_root`は`~/Evaluation/experiment_results`である．

```text
<session>/
├── summary.csv
├── attempt_001/
│   ├── metadata.yaml
│   ├── sensor.log       # sensorを起動した場合
│   ├── slam.log
│   ├── logger.log
│   ├── rosbag.log
│   ├── roscore.log      # roscoreを起動した場合
│   └── data/            # loggerが起動すると作成
└── attempt_002/
    └── ...
```

- `summary.csv`：試行番号，目標成功番号，状態，終了理由，開始・終了時刻，所要時間，試行ディレクトリ
- `metadata.yaml`：実行コマンド，設定元のパス，待機時間，状態，終了理由，終了コードなど
- `*.log`：各プロセスの標準出力と標準エラー
- `data/`：同梱loggerが直接保存する`odom_001.csv`と任意の監視CSV．各試行が独立したディレクトリを使用する．

従来の設定向けに`logger.collect_from`と`collect_patterns`によるコピー回収も利用できる．付属設定では使用しない．

---

## Repository Structure

| ファイル・ディレクトリ | 役割 |
|---|---|
| `slam_logger/` | Odometry記録，任意の監視，保存済みCSVの解析 |
| `scripts/logger_node.py` | 同梱loggerのROSノード起動 |
| `scripts/evaluate_odom.py` | 保存済みCSVの速度・角速度解析と任意の描画 |
| `config/logger/` | FAST-LIO2・NV-LIOMのlogger設定 |
| `tests/` | loggerと実験設定の回帰テスト |
| `scripts/run_experiment.py` | コマンドライン引数の解析と実験開始 |
| `slam_experiment/config.py` | YAML読込，共通設定のマージ，引数の展開 |
| `slam_experiment/runner.py` | 実験の反復，起動・監視・終了，結果保存 |
| `slam_experiment/process_manager.py` | 外部プロセスの起動・停止とログ管理 |
| `config/` | 共通設定，条件別設定，設定項目の説明 |

---

## Logger Usage

ROS環境を読み込んだシェルでloggerを単独起動する例：

```bash
python3 scripts/logger_node.py --config config/logger/fastlio2.yaml --output-dir /tmp/slam_logger_output
```

- `--config`：logger設定を指定
- `--output-dir`：設定内の出力先を上書き．省略時は付属設定の`results/manual_logger/`へ保存

保存済みCSVを解析する例：

```bash
python3 scripts/evaluate_odom.py /path/to/attempt_001/data/odom_001.csv --plot
```

- `--plot`：解析CSVに加えてPNGを生成
- `--config`：任意の正解軌跡設定を読み込む
- `--gt`：正解軌跡CSVを直接指定（時刻はナノ秒）
