# Configuration

## Variables

| Section | Variable | Type | Description |
|---|---|---|---|
| `experiment` | `name` | string | 実験名 |
| `experiment` | `result_root` | string | 実験結果の保存先 |
| `experiment` | `required_successes` | int | 取得する正常終了試行数 |
| `experiment` | `max_failures` | int | 許容する失敗試行数 |
| `experiment` | `poll_interval_s` | float | プロセス状態の監視周期 [s] |
| `experiment` | `sensor_startup_delay_s` | float | センサ起動後の待機時間 [s] |
| `experiment` | `slam_startup_delay_s` | float | SLAM起動後の待機時間 [s] |
| `experiment` | `logger_startup_delay_s` | float | logger起動後の待機時間 [s] |
| `experiment` | `max_bag_duration_s` | float / null | rosbag再生の最大時間 [s]．`null`で制限なし |
| `ros` | `use_sim_time` | bool | ROS時刻の切り替え |
| `ros` | `setup_scripts` | list | 実行前に読み込むROS環境設定 |
| `sensor` | `command` | list | センサの起動コマンド |
| `slam` | `command` | list | SLAMの起動コマンド |
| `logger` | `command` | list | `slam_logger`の起動コマンド |
| `logger` | `collect_from` | string | logger出力ファイルの収集元 |
| `logger` | `collect_patterns` | list | 収集対象のファイル形式 |
| `bag` | `command` | list | rosbagの再生コマンド |

## rosbag Options

| Option | Description |
|---|---|
| `--clock` | `/clock`を発行 |
| `-s <sec>` | bag先頭から指定秒数をスキップして再生 |
