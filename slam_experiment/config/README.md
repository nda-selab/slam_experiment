# Configuration

## Folders

| Folder | Description |
|---|---|
| bag | シーケンスのrosbag |
| preprocess | 前処理法 |
| sensor | センサ種類 |
| slam | SLAM種類 |

## Settings

| Section | Variable | Type | Description |
|---|---|---|---|
| `experiment` | `name` | string | 実験名 |
|  | `includes` | list[string] | 順番に統合する設定YAMLのパス |
|  | `common` | string | 従来形式の共通設定YAMLのパス |
| `experiment` | `result_root` | string | 実験結果の保存先 |
| `experiment` | `required_successes` | int | 取得する正常終了試行数 |
| `experiment` | `max_failures` | int | 許容する失敗試行数 |
| `experiment` | `max_bag_duration_s` | float / null | rosbag再生の最大時間 [s]．`null`で制限なし |
| `experiment` | `poll_interval_s` | float | プロセス状態の監視周期 [s] |
| `startup` | `sensor_delay_s` | float | センサ起動後の待機時間 [s] |
| `startup` | `preprocess_delay_s` | float | 前処理起動後の待機時間 [s] |
| `startup` | `slam_delay_s` | float | SLAM起動後の待機時間 [s] |
| `startup` | `logger_delay_s` | float | logger起動後の待機時間 [s] |
| `shutdown` | `post_bag_delay_s` | float | rosbag終了後にSLAM処理完了を待つ時間 [s] |
| `shutdown` | `logger_shutdown_delay_s` | float | SLAM停止後にlogger停止まで待つ時間 [s] |
| `ros` | `use_sim_time` | bool | ROS時刻の切り替え |
| `ros` | `setup_scripts` | list[string] | 実行前に順番に読み込むROS環境設定スクリプト |
| `sensor` | `command` | list | センサの起動コマンド |
| `preprocess` | `command` | list | 任意の前処理コマンド |
| `preprocess` | `node_name` | string | ROSプライベートパラメータを読み込むノード名 |
| `preprocess` | `param_files` | list[string] | ノード起動前に順に読み込むROSパラメータYAML |
| `preprocess` | `params` | mapping | `param_files`の後に上書きするROSパラメータ |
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

実行前に，`config/common.yaml`と`config/{sensor,slam,bag,preprocess}/`の部品を利用環境に合わせて変更する．

- `ros.setup_scripts`：ROSと各ワークスペースのsetupスクリプト
- `sensor.command`，`slam.command`，`logger.command`：起動コマンドと設定ファイルのパス
- `bag.command`：rosbagファイルのパスと再生オプション
- `experiment.result_root`：結果の保存先
- `slam_logger/config/*.yaml`：記録するOdometryトピックと任意の監視設定

付属のloggerコマンドは`{repo_root}`で本リポジトリの絶対パスを参照し，`--output-dir {trial_dir}/data`で試行ごとの保存先を指定する．別途`slam_logger`を配置する必要はない．

コマンドは，引数ごとに要素を分けたYAMLリストで指定する．パスやコマンド引数では`~`と環境変数を展開できる．

### 選択できる条件

| オプション | 選択肢 |
|---|---|
| `--sensor` | `velodyne`（省略時も同じ） |
| `--slam` | `fastlio2`，`nvliom`，`voxelmap` |
| `--bag` | `longcorridor`（130秒から再生），`multifloor`（先頭から再生） |
| `--augmentation` | `none`（省略時），`spot`，`geometry`，`hybrid`，`nn` |

`voxelmap` と `longcorridor` の組み合わせはSLAM設定がないため選択できない．拡張法は `spot`，`geometry`，`hybrid`，`nn` である．前処理のコマンドとROSパラメータは`config/preprocess/augslam_*.yaml`に記述する．ランナーは`param_files`を`node_name`のプライベート名前空間に読み込み，`params`を反映してからノードを起動する．前処理は `/velodyne_points` を購読して `/augmented_cloud` を発行する．`mark_intensity`はAugSLAMの共通設定の値を使用する．

`nn`は最近傍点中間点補間法であり，`config/preprocess/augslam_nn.yaml`から`cloud_augmenter_nn`を起動する．`num_aug_points`は使用しないため，`--num-aug-points`との併用は不可とする．

SLAMは`config/slam/*.yaml`の`slam.command`に従い，`roslaunch <package> <launch_file>`で各SLAMパッケージのlaunchを直接起動する．拡張条件では，FAST-LIO2とVoxelMapは`mapping_velodyne_<bag>_aug.launch`，NV-LIOMは`run_<bag>_aug.launch`を使用する．`<bag>`には選択した`longcorridor`または`multifloor`が入る．各launchと読み込む設定YAMLはSLAMワークスペース側に用意し，入力点群を`/augmented_cloud`に設定する．入力トピックの設定キーは，FAST-LIO2とVoxelMapが`common.lid_topic`，NV-LIOMが`nv_liom.lidarTopic`である．

標準条件はCLIで組み立てる．独自の条件別YAMLは`--config`で指定できる．

付属設定では成功目標は5回，`max_failures`は5，bag再生時間の上限はなしである．共通設定では起動後待機を各5秒，監視周期を0.5秒，bag終了後待機を5秒，SLAM停止後のlogger待機を2秒としている．
