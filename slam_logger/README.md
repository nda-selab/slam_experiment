# Odometry記録

`fastlio2.yaml`，`nvliom.yaml`，`voxelmap.yaml`は記録するOdometryトピックと監視対象のROSノードが異なる．使用するSLAMに合うファイルを選ぶ．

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
| `bag_end_detector` | `cloud_topic` | string | 終了判定に使用する`PointCloud2`トピック．機能を有効にする場合は必須 |
| `bag_end_detector` | `cloud_quiet_time_s` | float | 点群の最終受信から無通信とみなすまでの実時間 [s] |
| `bag_end_detector` | `odom_quiet_time_s` | float | Odometryの最終受信から無通信とみなすまでの実時間 [s] |
| `bag_end_detector` | `clock_quiet_time_s` | float | `/clock`の最終受信から無通信とみなすまでの実時間 [s] |
| `bag_end_detector` | `check_period_s` | float | 終了条件を確認する周期 [s] |
| `ground_truth` | `csv_path` | string | オフライン解析用の正解軌跡CSV．空文字列で未指定．相対パスはこのYAMLの位置を基準に解決 |

自動終了を有効にすると，点群または`/clock`の無通信とOdometryの無通信を確認してloggerを終了する．Odometryを一度も受信しなかった場合は，点群の無通信で終了する．各無通信時間と確認周期には正の値を指定する．

---

## Logger Usage

ROS環境を読み込んだシェルでloggerを単独起動する例：

```bash
python3 slam_logger/cli.py --config slam_logger/config/fastlio2.yaml --output-dir /tmp/slam_logger_output
```

- `--config`：logger設定を指定
- `--output-dir`：設定内の出力先を上書き．省略時は付属設定の`results/manual_logger/`へ保存

保存済みCSVを解析する例：

```bash
python3 slam_evaluation/cli_odom.py /path/to/attempt_001/data/odom_001.csv --plot
```

- `--plot`：解析CSVに加えてPNGを生成
- `--config`：評価設定または既存のlogger設定を読み込む
- `--gt`：正解軌跡CSVを直接指定（既定の時刻単位はナノ秒）
- GTなしの場合は従来の速度・オイラー角変化率CSVとPNGを出力する．GTありの場合は[軌跡評価](../slam_evaluation/README.md)を行う．


---
