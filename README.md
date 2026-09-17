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
| `scripts/evaluate_odom.py` | 保存済みCSVの軌跡評価と任意の描画 |
| `slam_evaluation/` | ROS非依存の補間・位置合わせ・誤差計算・統計・描画 |
| `scripts/compare_results.py` | 評価済みの複数試行・手法の比較 |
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
- `--config`：評価設定または既存のlogger設定を読み込む
- `--gt`：正解軌跡CSVを直接指定（既定の時刻単位はナノ秒）
- GTなしの場合は従来の速度・オイラー角変化率CSVとPNGを出力する．GTありの場合は以下の軌跡評価を行う．


---

## Trajectory Evaluation

保存済みの推定軌跡とGTからオフラインで評価する．ROSの起動は不要である．実験実行の成功判定とは独立しており，実験終了時の自動評価は行わない．

### Installation

```bash
pip3 install -r requirements-evaluation.txt
```

### Single Trial

```bash
python3 scripts/evaluate_odom.py \
  /path/to/attempt_001/data/odom_001.csv \
  --config config/evaluation.yaml \
  --gt /path/to/ground_truth.csv \
  --output-dir /path/to/attempt_001/evaluation/odom_001 \
  --plot
```

| オプション | 内容 |
|---|---|
| `--gt` | GTを指定し，設定の`gt_csv`を上書きする |
| `--output-dir` | 新しい保存先．省略時は推定CSVの親ディレクトリの一つ上にある`evaluation/<CSV stem>/` |
| `--plot` | 誤差，位置，姿勢，速度，角速度，3D軌跡のSVGを追加保存 |
| `--estimate-time-unit` / `--gt-time-unit` | `s`，`ms`，`us`，`ns`，`auto`．既定は推定`s`，GT`ns` |
| `--time-min` / `--time-max` | GT先頭時刻からの経過秒．片側のみ指定可能．統計と描画の両方に適用 |
| `--alignment` | `none`，`initial`，`se3`．既定は`none` |
| `--position-error-frame` | 位置誤差の座標系：`world`，`gt_body`，`odom_body` |
| `--linear-velocity-error-frame` | 速度誤差の座標系．同上 |
| `--angular-velocity-error-frame` | 角速度誤差の座標系．同上 |

設定ファイルのキーはハイフンをアンダースコアに置き換えた名前とする．GTは`gt_csv`で指定する．設定内の相対GTパスは設定ファイルの場所を基準とし，CLIの相対パスは実行ディレクトリを基準とする．CLI指定を優先する．既存のlogger設定の`ground_truth.csv_path`も読み込める．

入力CSVの列：

```text
timestamp,p_w_b_x,p_w_b_y,p_w_b_z,q_w_b_x,q_w_b_y,q_w_b_z,q_w_b_w
```

位置はm，クォータニオンはbodyからworldへの回転を表す．GTは互換性のため`roll_deg,pitch_deg,yaw_deg`による姿勢入力にも対応する．欠損・非有限値・ゼロクォータニオン・重複または逆順の時刻はエラーとする．`auto`は絶対時刻の桁数に基づく推定であり，相対時刻では単位を明示する．時刻オフセットとセンサ外部パラメータの補正は事前に行う．

### Evaluation Rules

- 推定時刻のうち指定区間とGT範囲に含まれるサンプルを使用する．有効な推定姿勢が2点以上必要である．区間端の推定姿勢は新しく生成しない．
- GT位置は線形補間，GT姿勢はSLERPで補間する．外挿は行わない．
- `none`は共通world座標系を前提とする．`initial`は最初の評価姿勢を一致させる一定の剛体変換を適用する．`se3`は評価区間全体の位置に最小二乗の剛体位置合わせを行い，姿勢にも同じ回転を適用する．スケールは変更しない．直線上など回転が一意に定まらない軌跡では`se3`を拒否する．
- 位置誤差は推定−GT，姿勢誤差は`R_gt^-1 R_est`の回転角とする．オイラー角は表示にのみ使う．
- 速度と角速度は推定とGTで同じ時間区間から計算する．角速度は相対回転の回転ベクトルを区間時間で割り，world座標系に揃えて差を取る．大きなサンプル欠落の区間も区間平均として扱うため，入力の記録周期を確認する．
- 誤差の既定座標系は`gt_body`とする．位置は各姿勢時刻，速度誤差のbody変換は区間中点，角速度誤差のbody変換は区間始点の姿勢を用いる．速度・角速度CSVの代表時刻は区間中点とする．
- 統計はサンプル等重みで，平均，母標準偏差，MAE，RMSE，最大絶対値を保存する．位置・速度・角速度は各成分とノルム，姿勢は回転角を集計する．時間重み付けは行わない．
- ATE・RPE専用の指標は未実装である．位置合わせ方法を含め，実際の評価条件を併記して結果を比較する．

### Outputs

```text
attempt_001/evaluation/odom_001/
├── evaluation_config.yaml
├── metadata.json
├── pose_errors.csv
├── motion_errors.csv
├── statistics.csv
└── plots/                   # --plot指定時
```

`pose_errors.csv`は位置・姿勢誤差と推定・GTの位置および表示用オイラー角，`motion_errors.csv`は速度・角速度誤差とworld座標系の推定・GT値を含む．誤差列の座標系は`evaluation_config.yaml`と`statistics.csv`に記録する．`metadata.json`は入力パス・SHA-256・実評価区間・サンプル数・位置合わせ変換を保存する．既存の出力ディレクトリは上書きしない．再評価時は新しい保存先を指定する．

### Batch Evaluation

多数のCSVを評価する場合は，対象一覧をYAMLに記述して一括実行できる．

[config/evaluation_batch.yaml](config/evaluation_batch.yaml)のCSVパスと出力先，参照する[config/evaluation.yaml](config/evaluation.yaml)の`gt_csv`と評価条件を編集する．

```yaml
evaluation_config: evaluation.yaml
output_dir: ../results/longcorridor
trials:
  - label: fastlio2_01
    group: fastlio2
    csv: ../data/fastlio2_01.csv
  - label: fastlio2_02
    group: fastlio2
    csv: ../data/fastlio2_02.csv
  - label: nvliom_01
    group: nvliom
    csv: ../data/nvliom_01.csv
```

```bash
python3 scripts/evaluate_batch.py --config config/evaluation_batch.yaml --plot
```

- `--config`：対象一覧YAMLを指定（必須）．`evaluation_config`，`output_dir`，`trials`を記述する．
- `--plot`：各試行の誤差等と比較結果のSVGを追加保存する．
- `label`：一意な試行名であり，出力ディレクトリ名にも使用する．`/`，`\`，`.`，`..`は使用できない．
- `group`：手法名．同一手法の反復試行に同じ名前を指定する．
- `csv`：評価する推定軌跡CSV．各試行に`label`，`group`，`csv`を指定する．

対象一覧内の相対パスは対象一覧YAMLの場所を基準に解決する．GTの相対パスは参照先の評価設定YAMLの場所を基準に解決する．全試行に共通の評価条件を適用し，開始前にファイルの存在とラベルの重複を検査する．

出力先の`trials/<label>/`に各試行の評価結果を保存し，2試行以上なら`comparison/`に試行別・手法別統計を自動保存する．1試行の場合は比較を省略する．解決済みの入力一覧を`batch_config.yaml`，共通評価条件を`evaluation_settings.yaml`に保存する．既存の出力先は上書きしない．途中で評価または比較に失敗した場合は停止し，それまでの結果を残すため，再実行には新しい出力先を指定する．以下と同じ比較条件を適用するため，実評価区間が一致しない場合は比較を拒否する．

### Compare Saved Trials

```bash
python3 scripts/compare_results.py \
  /path/to/fastlio_trial1/evaluation/odom_001 \
  /path/to/fastlio_trial2/evaluation/odom_001 \
  /path/to/nvliom_trial1/evaluation/odom_001 \
  --labels fastlio_1 fastlio_2 nvliom_1 \
  --groups fastlio fastlio nvliom \
  --output-dir /path/to/comparison \
  --plot
```

- `--labels`：入力順の一意な試行名．省略時は入力パスを使う．
- `--groups`：入力順の手法名．同じ手法の反復試行に同じ名前を指定する．省略時は試行名を使う．
- `trial_statistics.csv`：試行ごとの全統計量．
- `group_statistics.csv`：手法ごとの試行数，RMSEの平均・母標準偏差・最小・最大，MAEの平均．各試行を等重みで集計する．
- `comparison_metadata.json`：入力一覧と比較条件．`--plot`指定時は試行別RMSEの`comparison.svg`も出力する．

GTの内容，評価設定，実際に採用された先頭・末尾時刻，指標定義が異なる結果は比較を拒否する．複数手法を比較する際は同じ評価区間を設定する．記録時刻が異なり実評価区間が一致しない場合も拒否するため，現在は共通の端点を持つデータを使う必要がある．サンプル数や内部の記録周期は一致を要求しないため，微分誤差の比較では周期の違いにも留意する．

### Tests

```bash
MPLCONFIGDIR=/tmp/slam-evaluation-mpl python3 -m unittest discover -s tests -v
```
