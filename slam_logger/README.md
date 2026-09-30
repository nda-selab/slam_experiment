# Odometry記録

`fastlio2.yaml`，`nvliom.yaml`，`voxelmap.yaml`は記録するOdometryトピックと監視対象のROSノードが異なる．使用するSLAMに合うファイルを選ぶ．

| Section | Variable | Type | Description |
|---|---|---|---|
| `odometry` | `topic` | string | 記録する`nav_msgs/Odometry`トピック |
| `odometry` | `output_dir` | string | 単独起動時の保存先．YAMLの位置を基準に解決し，`--output-dir`を優先 |
| `odometry` | `flush_every` | int | 指定メッセージ数ごとにCSVをフラッシュ |
| `odometry_performance` | `enabled` | bool | 周期・周波数・遅延の記録．既定は無効 |
| `odometry_health` | `enabled` | bool | Odometryの異常検出．付属の3種類の設定では有効．セクション省略時は無効 |
| `odometry_health` | `max_linear_speed_m_s` | float | 位置差とメッセージ時刻差から求める移動速度の上限 [m/s]．既定は5.0 |
| `odometry_health` | `max_angular_speed_deg_s` | float | クォータニオン間の最短回転角とメッセージ時刻差から求める回転速度の上限 [度/s]．既定は180.0 |
| `odometry_health` | `consecutive_violations` | int | 同じ指標で上限を連続超過したときに失敗とする回数．既定は1 |
| `resource_monitor` | `enabled` | bool | CPU・メモリ監視．既定は無効．`psutil`が必要 |
| `resource_monitor` | `node_name` | string | 監視するROSノード名 |
| `resource_monitor` | `sampling_hz` | float | リソース監視の周期 [Hz] |
| `bag_end_detector` | `enabled` | bool | 無通信によるloggerの自動終了と点群を起点とする経過実時間の記録．付属設定では有効 |
| `bag_end_detector` | `cloud_topic` | string | 終了判定に使用する`PointCloud2`トピック．機能を有効にする場合は必須 |
| `bag_end_detector` | `raw_cloud_topic` | string | 前処理前の初回受信時刻を記録する`PointCloud2`トピック．付属設定は`/velodyne_points`．省略時は記録しない |
| `bag_end_detector` | `cloud_quiet_time_s` | float | 点群の最終受信から無通信とみなすまでの実時間 [s] |
| `bag_end_detector` | `odom_quiet_time_s` | float | Odometryの最終受信から無通信とみなすまでの実時間 [s] |
| `bag_end_detector` | `clock_quiet_time_s` | float | `/clock`の最終受信から無通信とみなすまでの実時間 [s] |
| `bag_end_detector` | `check_period_s` | float | 終了条件を確認する周期 [s] |
| `ground_truth` | `csv_path` | string | オフライン解析用の正解軌跡CSV．空文字列で未指定．相対パスはこのYAMLの位置を基準に解決 |

自動終了を有効にすると，点群または`/clock`の無通信とOdometryの無通信を確認してloggerを終了する．Odometryを一度も受信しなかった場合は，点群の無通信で終了する．各無通信時間と確認周期には正の値を指定する．

## 経過実時間の記録

付属設定では`bag_end_detector.enabled: true`により，logger終了時に`summary_runtime_<番号>.csv`を出力する．実験ランナー使用時の保存先は各試行の`data/`である．

| Column | Description |
|---|---|
| `raw_cloud_first_wall_s` | A：`/velodyne_points`の初回受信時刻（Unix時刻，秒） |
| `raw_cloud_to_last_odom_s` | C−A：前処理前の点群初回受信からOdometry最終受信までの経過実時間 [s] |
| `cloud_to_last_odom_s` | C−B：`/augmented_cloud`初回受信からOdometry最終受信までの経過実時間 [s]（既存項目） |
| `wall_elapsed_s` | logger起動から終了までの経過実時間 [s] |

時刻はloggerの受信コールバックで`time.time()`により取得する．メッセージの`header.stamp`やROSシミュレーション時刻ではない．OS時計の補正の影響を受ける．Aは最初の1回だけ保存し，後続の点群で更新しない．`/augmented_cloud`が流れない条件でも，前処理前の点群とOdometryを受信できればC−Aを記録する．

新規2項目は必要な受信時刻がない場合に空欄となる．既存の`cloud_to_last_odom_s`は計測できない場合に従来どおり`0.0`となる．前処理前の点群購読には`bag_end_detector.enabled: true`が必要であり，終了判定は引き続き`cloud_topic`と`/clock`，Odometryの無通信を使用する．

C−Aには入力待ちと前処理・SLAMの処理が含まれる．C−AとC−Bの差は初回点群の前処理出力までの遅延であり，全点群の前処理単独の累積処理時間ではない．

## Odometry異常検出

`config/fastlio2.yaml`，`config/nvliom.yaml`，`config/voxelmap.yaml`の`odometry_health`で設定する．既存の実験コマンドをそのまま使用でき，点群拡張の有無にかかわらず監視する．

```yaml
odometry_health:
  enabled: true
  max_linear_speed_m_s: 5.0
  max_angular_speed_deg_s: 180.0
  consecutive_violations: 1
```

閾値は有限の正の数，連続回数は正の整数を指定する．初期値は暫定値であり，正常時の運動と失敗例に合わせて調整する．連続回数を2以上にすると単発の超過を許容するが，1回だけ位置が飛ぶ異常を見逃す場合がある．移動速度と回転速度の連続回数は個別に数え，閾値以下でリセットする．

メッセージの`header.stamp`を使用するため，再生速度や受信処理の遅延を速度計算に使用しない．最初のサンプルは比較基準とし，同一時刻は速度判定を省略して前の基準を維持する．時刻が逆転した場合は基準と連続回数をリセットする．姿勢はクォータニオンを正規化し，符号反転と±180度の境界を考慮する．位置・姿勢・時刻のNaN/Inf，ゼロノルムなどの無効なクォータニオンは連続回数に関係なく即座に失敗とする．

最初の異常を`<trial_dir>/odometry_failure.yaml`に保存する．理由，メッセージ時刻，検出時刻，位置・姿勢，適用設定を記録し，速度超過では検出値・閾値・時刻差・移動量・回転量も保存する．実験ランナーがこのファイルを検出して試行を停止し，失敗として再試行する．単独logger起動時は出力先の`odometry_failure_<番号>.yaml`へ保存し，記録を継続する．

この監視は位置推定の発散の検出を目的とし，地図の範囲や軌跡精度を直接検証しない．緩やかなドリフト，Odometryに現れない地図の破綻，Odometryの未受信・停止はこの機能の判定対象外である．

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
