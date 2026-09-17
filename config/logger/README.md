# Configuration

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
| `bag_end_detector` | `cloud_topic` | string |  |
| `bag_end_detector` | `cloud_quiet_time_s` | float |  |
| `bag_end_detector` | `odom_quiet_time_s` | float |  |
| `bag_end_detector` | `clock_quiet_time_s` | float |  |
| `bag_end_detector` | `check_period_s` | float |  |
| `ground_truth` | `csv_path` | string | オフライン解析用の正解軌跡CSV．空文字列で未指定 |
