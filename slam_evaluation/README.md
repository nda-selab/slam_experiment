# 軌跡評価

`evaluation.yaml`は位置合わせ，誤差の座標系，APE・RPEの時間グリッドと欠測条件を定義する．`evaluation_batch_*.yaml`は一括評価で使用する正解軌跡，時間単位，評価区間，試行，出力先を定義する．

## evaluation.yaml

| Variable | Type | Description |
|---|---|---|
| `alignment` | string | 推定軌跡の座標合わせ．`none`は変換なし，`initial`は最初の有効APE時刻の位置・姿勢を一致，`se3`は有効APE時刻の位置を剛体変換で最小二乗合わせする．`common`比較時は全試行共通の有効時刻で再計算する．スケールは変更しない |
| `position_error_frame` | string | 位置誤差の成分を表す座標系．`world`，`gt_body`，`odom_body`から選ぶ |
| `linear_velocity_error_frame` | string | 並進速度誤差の成分を表す座標系．選択肢は同じ．各時間区間の中間姿勢を使用する |
| `angular_velocity_error_frame` | string | 角速度誤差の成分を表す座標系．選択肢は同じ．各時間区間の開始姿勢を使用する |
| `ape_step_sec` | float | GT先頭時刻を基準としたAPE評価時刻の刻み［s］．既定は`0.1` |
| `ape_max_gap_sec` | float | APEの補間で許容する推定・GTのサンプル間隔［s］．既定は`1.0`．上限を超える間隔の内部では補間しない．実サンプルに一致する時刻は使用する |
| `rpe_delta_sec` | float | RPEで比較する相対移動の時間幅［s］．既定は`1.0` |
| `rpe_step_sec` | float | GT先頭時刻を基準としたRPE開始時刻の刻み［s］．既定は`0.1` |
| `rpe_max_gap_sec` | float | RPE区間内で許容する入力サンプル間隔の上限［s］．既定は`1.0`．推定・GTのいずれかが超える区間を含むペアは除外する |

`gt_body`は正解軌跡の機体座標系，`odom_body`は推定軌跡の機体座標系を表す．入力CSVには`timestamp`，`p_w_b_x/y/z`，`q_w_b_x/y/z/w`が必要である．正解軌跡に限り，四元数の代わりに`roll_deg`，`pitch_deg`，`yaw_deg`も使用できる．

単一試行では`--gt`で正解軌跡を指定し，必要に応じて時間単位と評価区間をCLIオプションで指定する．単一試行用の独自設定YAMLにこれらの値を記載することもできる．

## evaluation_batch_*.yaml

| Section | Variable | Type | Description |
|---|---|---|---|
|  | `evaluation_config` | string | 共通の評価条件を定義したYAMLファイル |
|  | `gt_csv` | string | このバッチの正解軌跡CSVファイル．実行前に設定する．`evaluation_config`にも記載されている場合はこちらを優先する |
|  | `estimate_time_unit` | string | 試行に共通する推定軌跡の`timestamp`の単位．`s`，`ms`，`us`，`ns`，`auto`から選ぶ |
|  | `gt_time_unit` | string | 正解軌跡の`timestamp`の単位．選択肢は同じ |
|  | `time_min` | float / null | 正解軌跡の最初の時刻から評価開始までの秒数．`null`で下限なし |
|  | `time_max` | float / null | 正解軌跡の最初の時刻から評価終了までの秒数．`null`で上限なし．`time_min`より大きくする |
|  | `comparison_mode` | string | 任意．`common`（既定）は共通サンプルで再計算，`per_trial`は各試行の評価値を保持して集計する |
|  | `min_common_interval_fraction` | float | 任意．比較に必要な実評価区間・有効APE時刻・有効RPEペアの共通割合．`0`より大きく`1`以下．既定は`0.98` |
|  | `output_dir` | string | 一括評価結果の新規保存先ディレクトリ．実行前に存在していてはならない |
| `trials` | `label` | string | 試行の一意な名前．結果のサブディレクトリ名にもなるため，`/`や`\`は使用できない |
| `trials` | `group` | string | 集計時に同一手法の試行をまとめるグループ名 |
| `trials` | `csv` | string | 推定軌跡の既存CSVファイル．ディレクトリではなくファイルを指定する |
| `trials` | `estimate_time_unit` | string | 任意．この試行だけバッチ共通の推定軌跡の時間単位を上書きする |

`evaluation_config`，`gt_csv`，`output_dir`，`trials[].csv`の相対パスは一括評価YAMLの位置を基準に解決する．`trials`には1件以上を指定する．`auto`はタイムスタンプの大きさから単位を推定するため，相対時刻のCSVでは単位を明示する．評価区間は統計とプロットの両方に適用する．

## 実行例

リポジトリのルートから実行する．単一試行では`--gt`を指定する．一括評価の設定はシーケンスとSLAMの組み合わせごとに分けている．各YAMLの入力CSVと出力先を確認する．`evaluation_batch_longcorridor_voxelmap.yaml`には未設定の`csv: null`があるため，実行前にCSVファイルのパスを設定する．

```bash
python3 slam_evaluation/cli_odom.py path/to/odom.csv --config slam_evaluation/config/evaluation.yaml --gt path/to/gt.csv --plot
python3 slam_evaluation/cli_batch.py --config slam_evaluation/config/evaluation_batch_multifloor_fastlio2.yaml --plot
```

---

## Trajectory Evaluation

保存済みの推定軌跡とGTからオフラインで評価する．ROSの起動は不要である．実験実行の成功判定とは独立しており，実験終了時の自動評価は行わない．

### Installation

```bash
pip3 install -r requirements-evaluation.txt
```

### Single Trial

```bash
python3 slam_evaluation/cli_odom.py \
  /path/to/attempt_001/data/odom_001.csv \
  --config slam_evaluation/config/evaluation.yaml \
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
| `--ape-step-sec` | APE評価時刻の刻み［s］．既定は`0.1` |
| `--ape-max-gap-sec` | APE補間で許容する推定・GTのサンプル間隔［s］．既定は`1.0` |
| `--rpe-delta-sec` | RPEの時間幅［s］．既定は`1.0` |
| `--rpe-step-sec` | RPE開始時刻の刻み［s］．既定は`0.1` |
| `--rpe-max-gap-sec` | RPE区間内で許容する推定・GTのサンプル間隔［s］．既定は`1.0` |

設定ファイルのキーはハイフンをアンダースコアに置き換えた名前とする．GTは`gt_csv`で指定する．設定内の相対GTパスは設定ファイルの場所を基準とし，CLIの相対パスは実行ディレクトリを基準とする．CLI指定を優先する．既存のlogger設定の`ground_truth.csv_path`も読み込める．

入力CSVの列：

```text
timestamp,p_w_b_x,p_w_b_y,p_w_b_z,q_w_b_x,q_w_b_y,q_w_b_z,q_w_b_w
```

位置はm，クォータニオンはbodyからworldへの回転を表す．GTは互換性のため`roll_deg,pitch_deg,yaw_deg`による姿勢入力にも対応する．欠損・非有限値・ゼロクォータニオン・重複または逆順の時刻はエラーとする．`auto`は絶対時刻の桁数に基づく推定であり，相対時刻では単位を明示する．時刻オフセットとセンサ外部パラメータの補正は事前に行う．

### Evaluation Rules

- 位置・姿勢の誤差（APE）とRPEは，以下のGT基準の共通時間グリッドを使う．速度・角速度は従来どおり，指定区間とGT範囲内の推定サンプルから計算する．そのため評価区間には有効な推定姿勢が2点以上必要である．
- 補間する軌跡の位置には線形補間，姿勢にはSLERPを用いる．外挿は行わない．
- `none`は共通world座標系を前提とする．`initial`は最初の有効APE時刻の位置・姿勢を一致させる．`se3`は有効APE時刻の位置に等重みの最小二乗剛体位置合わせを行い，姿勢にも同じ回転を適用する．スケールは変更しない．直線上など回転が一意に定まらない軌跡では`se3`を拒否する．速度・角速度の評価にも，単体APE評価で求めた同じ一定の変換を適用する．
- 位置誤差は推定−GT，姿勢誤差は`R_gt^-1 R_est`の回転角とする．オイラー角は表示にのみ使う．
- 速度と角速度は推定とGTで同じ時間区間から計算する．角速度は相対回転の回転ベクトルを区間時間で割り，world座標系に揃えて差を取る．大きなサンプル欠落の区間も区間平均として扱うため，入力の記録周期を確認する．
- 誤差の既定座標系は`gt_body`とする．位置は各姿勢時刻，速度誤差のbody変換は区間中点，角速度誤差のbody変換は区間始点の姿勢を用いる．速度・角速度CSVの代表時刻は区間中点とする．
- 統計は平均，中央値，母標準偏差，MAE，RMSE，最大絶対値を保存する．位置・速度・角速度は各成分とノルム，姿勢は回転角を集計する．APE・RPEは等間隔グリッド上の有効時刻・ペアを等重みで集計する．速度・角速度は元の推定サンプルの各時間区間を等重みで集計する．
- ATE専用の指標名は未実装である．位置合わせ方法を含め，実際の評価条件を併記して結果を比較する．

### Absolute Pose Error (APE)

既存の`position_error_norm`［m］は並進APE，`attitude_angle_error`［deg］は回転APEを表す．`position_x/y/z_error`は指定座標系での位置誤差の各成分である．指標名は維持し，評価時刻を`GT先頭時刻 + k * ape_step_sec`（整数`k`）に統一する．元の推定軌跡とGTを独立に補間してから位置合わせと誤差計算を行う．APEは時間で割らず，単位はm・degのままとする．

`ape_step_sec`と`ape_max_gap_sec`には有限の正数を指定する．指定評価区間および両軌跡の範囲外は使用しない．推定またはGTの長いサンプル間隔の内部では補間しないが，実サンプルに一致する時刻は使用する．有効時刻が0点の場合は評価をエラーで終了する．刻みを細かくしても低周波数の入力で失われた動きは復元できないため，実際の記録周期に応じて設定する．

単体評価ではその試行の有効時刻で位置合わせする．比較では全入力試行で共通する有効時刻を選び直し，`initial`はその先頭時刻，`se3`はその全時刻の点群で位置合わせを再計算する．既に計算した誤差を抽出するだけではなく，保存した補間位置・四元数からAPEを再計算する．`se3`の共通点群が退化する場合は比較も拒否する．試行ごとの統計を求めた後，group内の試行を等重みで集計する．

```yaml
alignment: initial
ape_step_sec: 0.1
ape_max_gap_sec: 1.0
rpe_delta_sec: 1.0
rpe_step_sec: 0.1
rpe_max_gap_sec: 1.0
```

### Relative Pose Error (RPE)

全試行・SLAMで，`t = GT先頭時刻 + k * rpe_step_sec`と`t + rpe_delta_sec`の相対移動を比較する．`k`は整数であり，評価区間や試行開始時刻に合わせてグリッドの原点を変更しない．両端が指定評価区間・推定軌跡・GTの範囲内にあるペアのみを使用する．元の推定軌跡とGTを独立に補間し，位置は線形補間，姿勢はSLERPを使う．外挿は行わない．

GTの姿勢を`Q`，推定姿勢を`P`とすると，誤差変換は`E = (Q(t)^-1 Q(t+delta))^-1 (P(t)^-1 P(t+delta))`である．並進ノルム・回転角に加え，並進ベクトルと回転ベクトルの各3成分を評価する．一定のworld座標系の剛体変換は相対姿勢の計算で相殺されるため，RPEは`alignment`によらない．入力のbody座標系と時刻は事前に揃える．

| 指標 | 単位 | 内容 |
|---|---|---|
| `rpe_translation_error` | m | 誤差変換の並進ノルム |
| `rpe_rotation_error` | deg | 誤差変換の回転角 |
| `rpe_translation_rate_error` | m/s | 並進RPEをペアの時間幅で割った値 |
| `rpe_rotation_rate_error` | deg/s | 回転RPEをペアの時間幅で割った値 |
| `rpe_translation_x/y/z_error` | m | 誤差変換の並進ベクトルの符号付き3成分 |
| `rpe_rotation_vector_x/y/z_error` | deg | 誤差変換の回転ベクトルの符号付き3成分 |
| `rpe_translation_rate_x/y/z_error` | m/s | 並進の各成分をペアの時間幅で割った値 |
| `rpe_rotation_vector_rate_x/y/z_error` | deg/s | 回転ベクトルの各成分をペアの時間幅で割った値 |

各成分の座標系は`gt_body_end`，すなわち区間開始の推定・GTの機体座標系を一致させたときのGT区間終点の機体座標系とする．誤差変換`E`の並進と回転ベクトルをそのまま使用し，`position_error_frame`などの設定には従わない．回転ベクトルは回転軸方向に回転角を掛けたものであり，roll・pitch・yaw角ではない．各3成分のノルムは対応する既存の並進ノルム・回転角と一致する．回転角が180度付近では回転ベクトルの軸の符号が切り替わることがある．

成分別にも平均，中央値，母標準偏差，MAE，RMSE，最大絶対値を保存する．符号付き平均では正負の誤差が相殺されるため，誤差の大きさはRMSE・MAEと合わせて確認する．従来の合成値4指標に各成分と時間正規化値12指標を加え，合計16指標を出力する．

時間正規化値も同じ`rpe_delta_sec`で比較する．誤差は時間幅に比例するとは限らないため，時間で割るだけでは異なる時間幅の評価は同等にならない．`rpe_step_sec`を小さくすると評価区間は重複する．ペア数は独立な観測数を意味しない．

RPEの3設定には有限の正数を指定する．`rpe_max_gap_sec`は実際の記録周期を踏まえ，全試行で共通の値を設定する．ペアの端点が実サンプルと一致する場合でも，内部に上限を超えるサンプル間隔があれば除外する．APEが各評価時刻の補間可否を判定するのに対し，RPEは区間全体を判定する．速度・角速度評価は区間平均を維持する．有効ペアが0件の場合は，RPEを0として扱わず評価をエラーで終了する．

```bash
python3 slam_evaluation/cli_odom.py path/to/odom.csv \
  --gt path/to/gt.csv --gt-time-unit ns \
  --rpe-delta-sec 1.0 --rpe-step-sec 0.1 --rpe-max-gap-sec 0.5 --plot
```

### Outputs

```text
attempt_001/evaluation/odom_001/
├── evaluation_config.yaml
├── metadata.json
├── pose_errors.csv
├── ape_samples.csv
├── motion_errors.csv
├── rpe_errors.csv
├── statistics.csv
├── runtime_statistics.csv
└── plots/                   # --plot指定時．statistics.svgを含む
```

`pose_errors.csv`は位置・姿勢誤差と推定・GTの位置および表示用オイラー角，`motion_errors.csv`は速度・角速度誤差とworld座標系の推定・GT値を含む．誤差列の座標系は`evaluation_config.yaml`と`statistics.csv`に記録する．`metadata.json`は入力パス・SHA-256・実評価区間・サンプル数・位置合わせ変換を保存する．既存の出力ディレクトリは上書きしない．再評価時は新しい保存先を指定する．

`pose_errors.csv`はAPEグリッド上のデータであり，`grid_index`と欠測による分割を示す`segment_id`も含む．`ape_samples.csv`は同じ有効時刻の位置合わせ前の推定・GT位置と四元数を保存する．比較時はこれを読み込むため，元の入力CSVを再読込する必要はない．`metadata.json`の`ape`には刻み，欠測閾値，候補・有効・欠測除外点数，有効率，補間方法，`initial`の基準時刻を保存する．`evaluated_pose_count`はAPE点数，`evaluated_estimate_pose_count`は速度評価に使用する元の推定点数，`excluded_pose_count`は評価区間外などで除外した元の推定点数である．`start_s`と`end_s`は最初と最後の有効APE時刻である．

`rpe_errors.csv`は有効ペアの`grid_index`，開始時刻`timestamp`，終了時刻`timestamp_end`，時間幅`delta_sec`，合成値・成分別・時間正規化値の16指標を保存する．時刻は秒である．`metadata.json`の`rpe`にはグリッド原点，評価時間幅，刻み，欠測の閾値，候補・有効・欠測除外ペア数，有効ペアの先頭開始・末尾終了時刻，補間方法，`component_frame: gt_body_end`，`rotation_representation: rotation_vector_degrees`を記録する．各成分の座標系は統計CSVの`frame`にも保存する．有効区間の詳細はCSVのペア一覧から確認できる．`--plot`では`plots/rpe_errors.svg`も生成し，横軸は各ペアの開始時刻とする．

RPEの6成分追加後の`schema_version`は`4`である．旧形式の評価結果との混在比較は拒否するため，同じ設定で再評価する．旧形式だけの比較と描画には引き続き対応するが，保存されていない成分は追加できない．

### Runtime Evaluation

GTを使う単体・一括評価では，入力`odom_<番号>.csv`と同じディレクトリの`summary_runtime_<番号>.csv`を自動で読み込み，`runtime_statistics.csv`に次の2列を1行で保存する．追加オプションは不要である．別名の軌跡CSVや番号の異なる実時間CSVとは自動で対応付けない．

| Column | Unit | Description |
|---|---|---|
| `raw_cloud_to_last_odom_s` | s | 元点群の初回受信からオドメトリの最終受信までの経過実時間（C−A） |
| `cloud_to_last_odom_s` | s | loggerの`cloud_topic`（拡張条件では`/augmented_cloud`）の初回受信からオドメトリの最終受信までの経過実時間（C−B） |

値はloggerが受信時の`time.time()`から算出した記録を使用する．bag再生中の入力待ちも含む試行全体の時間であり，評価CLIの実行時間やCPU計算時間ではない．`time_min`・`time_max`や比較時の共通評価区間では切り詰めない．実時間を比較する試行では，bag範囲・再生速度・実行環境などの条件を揃える．両指標の差は初回元点群から初回拡張点群までの遅延であり，拡張処理単独の累積時間ではない．

実時間CSV・列・値がない場合は空欄とし，精度評価は継続する．loggerが未計測時に記録する`cloud_to_last_odom_s`の`0.0`も欠損扱いとする．負数・非有限値・数値に変換できない値は警告して欠損扱いとし，読み込み不能またはデータ行が1行でないCSVは警告して両指標を欠損扱いとする．`metadata.json`の`runtime`には参照先，利用可能な指標，`scope: whole_trial`を保存する．

2試行以上の一括評価と`cli_compare.py`では，`trial_runtime_statistics.csv`に`label`・`group`と2指標を保存し，`group_runtime_statistics.csv`に手法・指標ごとの`unit`，全試行数`trial_count`，有効記録数`valid_trial_count`，平均`mean`，母標準偏差`std`，最小`min`，最大`max`を保存する．有効な試行のみを等重みで集計する．有効記録が0件なら統計値は空欄，1件なら標準偏差は0とする．

`--plot`で生成する`comparison_viewer.html`は「精度・軌跡」と「実時間」のタブで切り替える．「実時間」タブでは元点群起点（C−A）・拡張点群起点（C−B）と表示するgroupを選択する．棒グラフは手法別の平均と±母標準偏差を示し，集計表には有効試行数／全試行数，平均・母標準偏差・最小・最大，試行別一覧には両指標を表示する．欠損値は「未計測」と表示し，0秒の棒に置き換えない．数値表示は小数第3位までとし，CSVの精度は維持する．「実時間の図をSVG保存」で選択中のグラフを保存できる．group検索・全選択・全解除は実時間タブ内で独立して動作し，タブ切り替え後も設定を保持する．タブにフォーカスした状態では左右矢印・Home・Endキーでも切り替えられる．

実時間データもHTMLに埋め込むため，生成後は元CSVやネットワーク接続なしで閲覧できる．比較ディレクトリに実時間CSVがない場合は案内を表示する．既存HTMLへ反映するには`python3 slam_evaluation/cli_compare.py --output-dir <比較ディレクトリ> --plots-only`で再生成する．実時間CSV自体がまだない比較結果は，比較を再実行してからHTMLを生成する．

比較時は保存済みの`runtime_statistics.csv`を使用するため，元のlogger出力は不要である．このファイルを持たない既存の評価結果は実時間のみ欠損として比較できる．実時間も含めるにはlogger出力を配置して単体・一括評価を再実行する．精度指標のスキーマは変更しない．

### Batch Evaluation

多数のCSVを評価する場合は，対象一覧をYAMLに記述して一括実行できる．

[evaluation_batch_longcorridor_fastlio2.yaml](config/evaluation_batch_longcorridor_fastlio2.yaml)など，対象のシーケンス・SLAMに対応するYAMLの`gt_csv`，時間単位，評価区間，試行CSVのパス，出力先を編集する．位置合わせと誤差の座標系は[evaluation.yaml](config/evaluation.yaml)で指定する．

```yaml
evaluation_config: evaluation.yaml
gt_csv: ../data/longcorridor_gt.csv
estimate_time_unit: s
gt_time_unit: ns
time_min: null
time_max: null
output_dir: ../../results/longcorridor_fastlio2
trials:
  - label: fastlio2_01
    group: fastlio2
    csv: ../data/fastlio2_01.csv
  - label: fastlio2_02
    group: fastlio2
    csv: ../data/fastlio2_02.csv
    # estimate_time_unit: ms  # このCSVの時刻がミリ秒の場合のみ指定
```

```bash
python3 slam_evaluation/cli_batch.py --config slam_evaluation/config/evaluation_batch_longcorridor_fastlio2.yaml --plot
```

- `--config`：対象一覧YAMLを指定（必須）．`evaluation_config`，`gt_csv`，`estimate_time_unit`，`gt_time_unit`，`time_min`，`time_max`，`output_dir`，`trials`を記述する．
- `--plot`：2試行以上の場合に`comparison/comparison_viewer.html`を追加保存する．各試行・比較結果のSVGは一括出力しない．必要な図はHTML画面からSVG保存できる．HTMLの時系列表示とそのSVGは最大600点に間引かれるが，CSVと評価値には影響しない．1試行の場合はHTMLも生成しない．
- `label`：一意な試行名であり，出力ディレクトリ名にも使用する．`/`，`\`，`.`，`..`は使用できない．
- `group`：手法名．同一手法の反復試行に同じ名前を指定する．
- `csv`：評価する推定軌跡CSV．各試行に`label`，`group`，`csv`を指定する．
- `trials[].estimate_time_unit`：試行の時間単位がバッチ共通の値と異なる場合に指定する．

対象一覧内の相対パスは対象一覧YAMLの場所を基準に解決する．全試行に共通の評価条件と評価区間を適用し，開始前にファイルの存在とラベルの重複を検査する．

各設定ファイルは新規の出力ディレクトリを使用する．別のSLAM設定を実行するときは，その設定固有の`output_dir`を指定する．異なるSLAMの結果をまとめて比較するときは，各出力先の`trials/<label>/`を`cli_compare.py`に渡す．

出力先の`trials/<label>/`に各試行の評価結果を保存し，2試行以上なら`comparison/`に試行別・手法別統計を自動保存する．1試行の場合は比較を省略する．解決済みの入力一覧を`batch_config.yaml`，バッチ共通の設定を`evaluation_settings.yaml`に，各試行で使用した時間単位を`trials/<label>/evaluation_config.yaml`に保存する．既存の出力先は上書きしない．途中で評価または比較に失敗した場合は停止し，それまでの結果を残すため，再実行には新しい出力先を指定する．

`comparison_mode`で集計方式を選択する．省略時は従来の`common`である．感度解析間で同じ試行の評価値を固定する場合は，バッチYAMLに次を追加する．

```yaml
comparison_mode: per_trial
```

`per_trial`は各試行の`statistics.csv`の全指標を再計算せず，group内の試行を等重みで集計する．APEの位置合わせも単体評価の結果を保持する．GT・評価設定・指標定義の一致は要求するが，共通区間・共通時刻・共通ペアの割合による拒否は行わず，`min_common_interval_fraction`は適用しない．各試行の有効点数・ペア数と共通割合はメタデータに記録する．評価できた範囲が試行間で異なる点に留意する．

HTMLとSVGのAPE・RPE時系列は各時刻で有効な試行から平均・標準偏差を求めるため，時刻によって寄与する試行数が異なる．統計表は時系列を再集計せず，保存済みの試行統計を使用する．軌跡は各試行の位置合わせを保持する．共通グリッドCSVは出力しない．既存の試行結果も`cli_compare.py --comparison-mode per_trial --output-dir <新規出力先> <試行ディレクトリ...>`で再集計できる．元の試行結果や既存の比較結果は上書きしない．

以下の共通時刻による再計算・閾値判定の説明は，既定の`comparison_mode: common`に適用する．

比較ではGTと評価条件の一致を確認し，実際の評価区間の共通部分が全試行を合わせた区間の指定割合以上であることを要求する．既定は全バッチ共通で98%とする．各試行の統計はその試行で評価できたサンプルから計算し，実際の区間と共通部分の割合を`comparison_metadata.json`に記録する．

APEでは共通の有効時刻数を全試行の有効時刻の和集合の点数で割った割合にも`min_common_interval_fraction`を適用する．共通時刻が0点または閾値未満なら比較を拒否する．共通時刻で位置合わせと統計を再計算するため，単体評価と比較結果のAPE統計が異なる場合がある．元の試行結果は変更せず，比較用の統計を`trial_statistics.csv`，再計算した位置・姿勢誤差を`ape_pose_errors/<入力順番号>.csv`，使用したグリッド番号を`ape_common_times.csv`に保存する．`comparison_metadata.json`の`ape_coverage`に共通点数・割合・各試行の有効点数・評価条件・共通の基準時刻を，`inputs[].ape_alignment_transform`に各試行の再計算した変換を保存する．速度・角速度は各単体評価の統計と位置合わせを維持する．

RPEの比較統計は全入力試行で共通する有効ペアだけで再計算し，その後group内の試行を等重みで集計する．共通ペア数を全試行の有効ペアの和集合の件数で割った割合にも`min_common_interval_fraction`を適用する．0件または閾値未満なら比較を拒否する．元の各試行の`statistics.csv`は変更せず，比較用の統計を`trial_statistics.csv`に保存するため，単体評価と比較結果のRPE統計が異なる場合がある．`comparison_metadata.json`の`rpe_coverage`に共通・和集合の件数，各試行の有効件数，共通割合，評価条件を保存し，`rpe_common_pairs.csv`に使用したグリッド番号を保存する．

### Compare Saved Trials

```bash
python3 slam_evaluation/cli_compare.py \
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
- `--min-common-interval-fraction`：比較に必要な実評価区間・有効APE時刻・有効RPEペアの共通割合．既定は`0.98`．
- `trial_statistics.csv`：試行ごとの全統計量．
- `group_statistics.csv`：手法ごとの試行数，RMSEとMAEそれぞれの平均・母標準偏差・最小・最大．各試行を等重みで集計する．
- `trial_runtime_statistics.csv` / `group_runtime_statistics.csv`：試行ごとの経過実時間と，手法ごとの有効記録数・平均・母標準偏差・最小・最大．詳細はRuntime Evaluationを参照する．
- `comparison_metadata.json`：入力一覧と比較条件．`--plot`指定時は試行別RMSEの`comparison.svg`，全手法の`group_statistics.svg`，手法ごとの`trial_statistics_*.svg`も出力する．SVG内の数値は小数第3位に丸め，CSVには元の精度を残す．

`--plot`指定時は各groupの`group_timeseries_*_pose.svg`と`group_timeseries_*_motion.svg`も出力する．線はgroup内の平均誤差，帯は±1標準偏差である．さらに`comparison_timeseries_pose.svg`と`comparison_timeseries_motion.svg`に全groupの平均線を重ねる．各成分の値は符号付きで，設定した誤差座標系に従う．時刻はGT開始からの経過秒にそろえる．APE図は共通の有効時刻で位置合わせを再計算した保存済みデータを使い，欠測区間を線や帯で接続しない．速度・角速度図は従来どおり各試行の共通区間内で誤差を線形補間し，外挿は行わない．

`comparison_viewer.html`はブラウザーで直接開ける選択式の比較画面である．指標と表示するgroupを選び，±1標準偏差の帯を切り替えられる．選択中の図はSVGで保存できる．図の下には選択したgroupと指標に対応する試行数，RMSEとMAEそれぞれの平均・標準偏差・最小・最大を表示する．これらの評価値は`group_statistics.csv`から読み込む．APE・RPEは共通の有効時刻・ペアで求めた試行別統計，速度・角速度は単体評価の統計を，group内で等重みに集計した値である．表示を軽くするため，埋め込む時系列は各group・各種類で最大600点に間引く．CSVと固定SVGの計算結果は変更しない．HTMLは`--plot`または`--plots-only`で生成する．

RPEは`group_timeseries_*_rpe.svg`，`comparison_timeseries_rpe.svg`およびHTMLの指標選択に追加される．RPEの比較図と統計には全試行共通の有効ペアを使い，欠測によって除外した区間は線や帯を接続しない．HTMLにはRPEの時間幅，開始時刻の刻み，共通ペア数も表示する．

成分別RPEとその時間正規化値も同じCSV・グラフ・HTMLに含める．HTMLではGT区間終点の機体座標系であることと，回転成分が回転ベクトルであることを表示する．`cli_batch.py`でも追加の有効化オプションは不要である．

HTMLの位置・姿勢指標にはAPEの刻み，共通点数，位置合わせ方法と`initial`の基準時刻を表示する．表示するgroupを切り替えても，位置合わせ・統計の対象は比較に入力した全試行で共通のままとする．

HTML下部の「GT・試行別の軌跡」では，GTと各試行の軌跡を重ねて表示する．group・試行ごとのチェックボックスとGTのチェックボックスで表示対象を選択する．初期状態では同じgroupは同色とし，試行は線種と凡例で識別する．誤差時系列の表示選択とは独立して操作できる．

- 表示方向：3D空間，XY・XZ平面（共通縮尺），XY平面，XZ平面を切り替える．右手XYZ座標系（X × Y = Z）を使用し，元の座標の符号は反転しない．各軸はm単位で，等しい縮尺を使用する．3Dは平行投影で，初期視点はX・Y・Zの正側から見下ろす．右上のXYZ矢印は各軸の正方向を示し，視点の回転に追従する．
- XY・XZの同時表示：「XY・XZ平面（共通縮尺）」では，上段にXY，下段にXZを配置する．X軸の範囲と横位置を揃え，両図で1 m当たりの描画サイズを統一する．YとZの範囲幅が異なっても共通の縮尺で描画し，それぞれの範囲幅に応じて描画枠の高さを変える．色・線種・凡例は共通とし，ズーム・移動も連動する．単独のXY・XZ表示では平面ごとに縮尺を計算する．
- 配色・線種：GTと各試行の色をカラーピッカーで指定し，実線・破線・点線・一点鎖線・長破線・二点鎖線を選択する．凡例とSVGにも同じ指定を反映する．
- 軸範囲：X・Y・Zごとに最小値と最大値を入力し，「範囲を適用」で反映する．両欄が空欄の軸は自動設定とする．片方だけの入力，非有限値，最小値以下の最大値は受け付けない．「全軸を自動に戻す」で手動指定を解除する．3Dでは指定範囲の箱で軌跡を切り取り，XY・XZでは表示する2軸の範囲を使用する．等縮尺を保つため，平面表示では範囲の縦横比に合わせて描画枠を調整する．
- 軸目盛：平面表示では最小値から最大値までを等間隔に分割し，両端を必ず含める．両端が`1・2・5 × 10ⁿ`の刻みの整数倍となる4～10区間を優先する．例えば`−2～6`は間隔2，`−5～45`は間隔5とする．各ラベルが重ならない分割数を選び，途中の目盛だけを省略しない．表示が狭い場合は分割数を減らす．任意の小数範囲やズーム・移動後の範囲で読みやすい刻みが両端に合わない場合は，5区間を目安に範囲全体を等分する．両端のラベル自体が近すぎる場合は両端の目盛のみとし，目盛位置を保ったままラベルを外側へずらす．数値は通常最大6桁の有効数字とし，狭い範囲で値を区別できるよう必要に応じて桁数を増やす．XY・XZの同時表示ではX軸の目盛値と横位置が上下で一致する．3Dでも各軸を等間隔に分割し，描画領域内に投影される目盛を表示する．SVGにも同じ目盛を保存する．
- 視点操作：3Dはドラッグで回転，Shift＋ドラッグで移動する．XY・XZはドラッグで移動する．ホイールまたは＋／−ボタンで拡大縮小し，「視点をリセット」で初期表示に戻す．図にフォーカスすると矢印キー，＋／−，Homeでも操作できる．
- SVG保存：「軌跡をSVG保存」で，選択したGT・試行，表示方向，現在の視点，凡例を含む`trajectories_3d.svg`，`trajectories_xy_xz.svg`，`trajectories_xy.svg`または`trajectories_xz.svg`を保存する．同時表示では上下の2図と共通の凡例を1枚のSVGに保存する．3Dも投影後の線をベクトルとして保存する．

範囲の適用時はズーム・移動を初期化する．XY・XZではその後のズーム・移動により表示範囲が変わるため，指定範囲へ戻すには再度「範囲を適用」または「視点をリセット」を使用する．視点や表示方向を切り替えても配色・線種・入力した軸範囲は保持する．

軌跡には比較ディレクトリの`ape_pose_errors/*.csv`を使用し，APE比較と同じ共通有効時刻・位置合わせ結果を表示する．選択を切り替えても位置合わせは再計算しない．GT・各試行をそれぞれ最大2000点に間引き，間引いた区間に欠測がある場合も線を接続しない．元のCSVや統計は変更しない．HTMLにデータと描画処理を埋め込むため，生成後は元CSVへのアクセスやネットワーク接続なしで閲覧・保存できる．比較用の軌跡CSVを持たない旧形式では軌跡欄に案内を表示し，誤差時系列の表示を継続する．

既存の比較ディレクトリからSVGとHTMLを再生成する場合：

```bash
python3 slam_evaluation/cli_compare.py --output-dir results/multifloor_fastlio2/comparison --plots-only
```

GTの内容，評価設定，指標定義が異なる結果や，実評価区間の共通部分が指定割合未満の結果は比較を拒否する．複数手法を比較する際は同じ評価区間を設定する．サンプル数や内部の記録周期は一致を要求しないため，微分誤差の比較では周期の違いにも留意する．

### Tests

```bash
MPLCONFIGDIR=/tmp/slam-evaluation-mpl python3 -m unittest discover -s tests -v
node --test tests/test_trajectory_geometry.js tests/test_trajectory_viewer.js tests/test_runtime_viewer.js
```

### 評価値一覧タブ

生成HTMLの「評価値一覧」タブは，groupを行，APEの位置X・Y・Z［m］・姿勢角［deg］とRPEの並進XYZ・回転ベクトルXYZを10列として表示する．既定値は試行別MAEの平均±母標準偏差であり，RMSEに切り替えられる．値は`group_statistics.csv`の集計結果を使用し，再計算しない．`common`・`per_trial`の両方式に対応する．表示は小数第3位までとし，未収録の成分は「—」で示す．group名による検索に対応し，各セルのツールチップに試行数と座標系を表示する．既存HTMLへの反映には`cli_compare.py --output-dir <比較ディレクトリ> --plots-only`で再生成する．

一覧の色は各成分のMAE／RMSE平均値を丸め前の値で判定する．ベースラインより小さい値は青，全group中の最小値は緑・太字とし，同率最小もすべて強調する．最小値の色を優先し，検索による行の絞り込みでは判定対象を変更しない．ベースラインは画面で選択でき，付属設定の無拡張group名（`fastlio2`，`loglio2`，`nvliom`，`voxelmap`，`voxelmapplus`）が1つだけ含まれる場合は自動選択する．未選択またはベースラインの成分が欠損している場合は，その成分の最小値のみ色付けする．

評価値一覧のgroupはチェックボックスで選択でき，既定は全選択である．検索・選択は精度表と処理時間表に共通して適用する．検索中の「全選択」「全解除」は検索に一致するgroupのみを対象とし，検索を解除してもチェック状態を保持する．色の判定対象は選択状態にかかわらず全groupとする．

同タブの処理時間表には，元点群起点・拡張点群起点の経過実時間を平均±母標準偏差［s］で表示する．`group_runtime_statistics.csv`の保存値を使用する．これは入力待ちを含む試行全体の経過時間であり，1フレーム当たりの計算時間ではない．未計測は「未計測」とし，各セルのツールチップに有効試行数を表示する．MAE／RMSE切り替えによって処理時間の値は変わらない．

「2つの表をMarkdownで一括保存」ボタンで，表示中のgroupの精度表と処理時間表を1つのUTF-8 Markdownファイルに保存する．ファイル名は`<比較結果名>_ape_rpe_<maeまたはrmse>_runtime_mean_std.md`とする．精度表は選択中のMAE／RMSEを反映し，ベースラインより小さいセルを太字，最小値を太字＋下線で表す．最小値の判定対象は非表示を含む全groupである．下線は`<u><strong>...</strong></u>`で表すため，HTML対応のMarkdownビューアーを使用する．両表とも画面と同じ小数第3位までの値を保存し，group名の表区切り文字・HTML・Markdown特殊文字はエスケープする．
