# 実験制御

条件別YAMLの`common`で`common.yaml`を読み込む．共通設定と条件別設定はセクションごとに統合し，同じ項目は条件別設定を優先する．`common`の相対パスは条件別YAMLの位置を基準に解決する．

## Variables

| Section | Variable | Type | Description |
|---|---|---|---|
| `experiment` | `name` | string | 実験名 |
|  | `common` | string | 共通設定YAMLのパス．条件別YAMLで指定する |
| `experiment` | `result_root` | string | 実験結果の保存先 |
| `experiment` | `required_successes` | int | 取得する正常終了試行数 |
| `experiment` | `max_failures` | int | 許容する失敗試行数 |
| `experiment` | `max_bag_duration_s` | float / null | rosbag再生の最大時間 [s]．`null`で制限なし |
| `experiment` | `poll_interval_s` | float | プロセス状態の監視周期 [s] |
| `startup` | `sensor_delay_s` | float | センサ起動後の待機時間 [s] |
| `startup` | `slam_delay_s` | float | SLAM起動後の待機時間 [s] |
| `startup` | `logger_delay_s` | float | logger起動後の待機時間 [s] |
| `shutdown` | `post_bag_delay_s` | float | rosbag終了後にSLAM処理完了を待つ時間 [s] |
| `shutdown` | `logger_shutdown_delay_s` | float | SLAM停止後にlogger停止まで待つ時間 [s] |
| `ros` | `use_sim_time` | bool | ROS時刻の切り替え |
| `ros` | `setup_scripts` | list[string] | 実行前に順番に読み込むROS環境設定スクリプト |
| `sensor` | `command` | list | センサの起動コマンド |
| `slam` | `command` | list | SLAMの起動コマンド |
| `logger` | `command` | list | `slam_logger`の起動コマンド |
| `bag` | `command` | list | rosbagの再生コマンド |

各`command`は実行ファイルと引数を要素ごとに記載するリストである．`result_root`，`setup_scripts`，各コマンド引数では`~`と環境変数を展開する．サンプルに含まれるROSワークスペースとbagファイルのパスは実行環境に合わせて変更する．

## rosbag Options

| Option | Description |
|---|---|
| `--clock` | `/clock`を発行 |
| `-s <sec>` | bag先頭から指定秒数をスキップして再生 |

## Command Variables

| Variable | Description |
|---|---|
| `{repo_root}` | 実行中の本リポジトリの絶対パス．カレントディレクトリに依存しない |
| `{trial_dir}` | 現在の試行ディレクトリの絶対パス |
| `{attempt}` | 試行番号 |
| `{target_success_index}` | 目標成功試行番号 |

---

## Configuration

実行前に，条件別YAML内の次の項目を利用環境に合わせて変更する．

- `ros.setup_scripts`：ROSと各ワークスペースのsetupスクリプト
- `sensor.command`，`slam.command`，`logger.command`：起動コマンドと設定ファイルのパス
- `bag.command`：rosbagファイルのパスと再生オプション
- `experiment.result_root`：結果の保存先
- `slam_logger/config/*.yaml`：記録するOdometryトピックと任意の監視設定

付属のloggerコマンドは`{repo_root}`で本リポジトリの絶対パスを参照し，`--output-dir {trial_dir}/data`で試行ごとの保存先を指定する．別途`slam_logger`を配置する必要はない．

コマンドは，引数ごとに要素を分けたYAMLリストで指定する．パスやコマンド引数では`~`と環境変数を展開できる．

### 実験条件

| 設定ファイル | データセット | SLAM | 再生開始位置 |
|---|---|---|---|
| [longcorridor_fastlio2.yaml](config/longcorridor_fastlio2.yaml) | Long Corridor | FAST-LIO2 | 先頭から130秒 |
| [longcorridor_nvliom.yaml](config/longcorridor_nvliom.yaml) | Long Corridor | NV-LIOM | 先頭から130秒 |
| [multifloor_fastlio2.yaml](config/multifloor_fastlio2.yaml) | Multi Floor | FAST-LIO2 | 先頭 |
| [multifloor_nvliom.yaml](config/multifloor_nvliom.yaml) | Multi Floor | NV-LIOM | 先頭 |
| [multifloor_voxelmap.yaml](config/multifloor_voxelmap.yaml) | Multi Floor | VoxelMap | 先頭 |

各条件は`common: common.yaml`で[共通設定](config/common.yaml)を読み込む．参照先は条件別YAMLのあるディレクトリを基準に解決し，同じ項目があれば条件別設定を優先して再帰的にマージする．

付属設定では成功目標は10回，`max_failures`は5，bag再生時間の上限はなしである．共通設定では起動後待機を各5秒，監視周期を0.5秒，bag終了後待機を5秒，SLAM停止後のlogger待機を2秒としている．設定項目の一覧は上の表を参照すること．

---

## Usage

以下のコマンドはリポジトリのルートで実行する．

### Dry Run

```bash
python3 slam_experiment/cli.py \
  --config slam_experiment/config/longcorridor_fastlio2.yaml \
  --dry-run
```

- `--config`：実験条件を記述したYAMLファイルを指定（必須）
- `--dry-run`：実験用プロセスを起動せず，展開後のコマンドとROS設定を表示

**Dry Runでも結果ディレクトリ，`metadata.yaml`，`summary.csv`を作成する．** また，指定されたsetupスクリプトを実際に読み込むため，ROS環境が必要である．各試行は`status: success`，`reason: dry_run`として記録されるが，実験の成功を確認するものではない．

### Run

```bash
python3 slam_experiment/cli.py \
  --config slam_experiment/config/longcorridor_fastlio2.yaml
```

成功試行の目標数を一時的に変更する場合：

```bash
python3 slam_experiment/cli.py \
  --config slam_experiment/config/longcorridor_fastlio2.yaml \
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
