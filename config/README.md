# Configuration

## Variables

| Section | Variable | Type | Description |
|---|---|---|---|
| `experiment` | `name` | string | 実験名 |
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
| `ros` | `setup_scripts` | list | 実行前に読み込むROS環境設定 |
| `sensor` | `command` | list | センサの起動コマンド |
| `slam` | `command` | list | SLAMの起動コマンド |
| `logger` | `command` | list | `slam_logger`の起動コマンド |
| `bag` | `command` | list | rosbagの再生コマンド |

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

## Logger

| Section | Variable | Type | Description |
|---|---|---|---|
| `odometry` | `topic` | string | 記録する`nav_msgs/Odometry`トピック |
| `odometry` | `output_dir` | string | 単独起動時の保存先．YAMLの位置を基準に解決し，`--output-dir`を優先 |
| `odometry` | `flush_every` | int | 指定メッセージ数ごとにCSVをフラッシュ |
| `odometry_performance` | `enabled` | bool | 周期・周波数・遅延の記録．既定は無効 |
| `resource_monitor` | `enabled` | bool | CPU・メモリ監視．既定は無効．`psutil`が必要 |
| `resource_monitor` | `node_name` | string | 監視するROSノード名 |
| `resource_monitor` | `sampling_hz` | float | リソース監視の周期 [Hz] |
| `bag_end_detector` | `enabled` | bool | 無通信による単独loggerの自動終了．実験制御から起動する場合は無効のまま使用 |
| `ground_truth` | `csv_path` | string | オフライン解析用の正解軌跡CSV．空文字列で未指定 |
