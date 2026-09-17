# 評価設定

`evaluation.yaml`は単一試行と一括評価に共通する評価条件を定義する．`evaluation_batch_*.yaml`は一括評価で使用する試行と出力先を定義する．

## evaluation.yaml

| Variable | Type | Description |
|---|---|---|
| `gt_csv` | string / null | 正解軌跡のCSVファイル．相対パスはこのYAMLの位置を基準に解決する．`null`の場合，評価実行前に設定するか単一試行では`--gt`で指定する |
| `estimate_time_unit` | string | 推定軌跡の`timestamp`の単位．`s`，`ms`，`us`，`ns`，`auto`から選ぶ．`auto`はタイムスタンプの大きさから推定する |
| `gt_time_unit` | string | 正解軌跡の`timestamp`の単位．選択肢は`estimate_time_unit`と同じ |
| `time_min` | float / null | 正解軌跡の最初の時刻から評価開始までの秒数．`null`で下限なし．統計とプロットの両方に適用する |
| `time_max` | float / null | 正解軌跡の最初の時刻から評価終了までの秒数．`null`で上限なし．`time_min`より大きくする |
| `alignment` | string | 推定軌跡の座標合わせ．`none`は変換なし，`initial`は評価区間の最初の位置・姿勢を一致，`se3`は評価区間の位置を剛体変換で最小二乗合わせする．スケールは変更しない |
| `position_error_frame` | string | 位置誤差の成分を表す座標系．`world`，`gt_body`，`odom_body`から選ぶ |
| `linear_velocity_error_frame` | string | 並進速度誤差の成分を表す座標系．選択肢は同じ．各時間区間の中間姿勢を使用する |
| `angular_velocity_error_frame` | string | 角速度誤差の成分を表す座標系．選択肢は同じ．各時間区間の開始姿勢を使用する |

`gt_body`は正解軌跡の機体座標系，`odom_body`は推定軌跡の機体座標系を表す．入力CSVには`timestamp`，`p_w_b_x/y/z`，`q_w_b_x/y/z/w`が必要である．正解軌跡に限り，四元数の代わりに`roll_deg`，`pitch_deg`，`yaw_deg`も使用できる．

## evaluation_batch_*.yaml

| Section | Variable | Type | Description |
|---|---|---|---|
|  | `evaluation_config` | string | 共通の評価条件を定義したYAMLファイル．`gt_csv`には既存の正解軌跡CSVを指定する |
|  | `output_dir` | string | 一括評価結果の新規保存先ディレクトリ．実行前に存在していてはならない |
| `trials` | `label` | string | 試行の一意な名前．結果のサブディレクトリ名にもなるため，`/`や`\`は使用できない |
| `trials` | `group` | string | 集計時に同一手法の試行をまとめるグループ名 |
| `trials` | `csv` | string | 推定軌跡の既存CSVファイル．ディレクトリではなくファイルを指定する |

`evaluation_config`，`output_dir`，`trials[].csv`の相対パスは一括評価YAMLの位置を基準に解決する．`trials`には1件以上を指定する．

## 実行例

リポジトリのルートから実行する．事前に`evaluation.yaml`の`gt_csv`を設定し，サンプルの絶対パスを実行環境に合わせて変更する．`evaluation_batch_multifloor.yaml`の`voxelmap`試行は`csv`にディレクトリが記載されているため，実際のOdometry CSVファイルのパスに修正する．

```bash
python3 scripts/evaluate_odom.py path/to/odom.csv --config config/evaluation/evaluation.yaml --plot
python3 scripts/evaluate_batch.py --config config/evaluation/evaluation_batch_multifloor.yaml --plot
```
