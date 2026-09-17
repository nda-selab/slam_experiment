# 実験設定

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
