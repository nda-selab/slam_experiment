# 軌跡評価

`evaluation.yaml`は位置合わせと誤差の座標系を定義する．`evaluation_batch_*.yaml`は一括評価で使用する正解軌跡，時間単位，評価区間，試行，出力先を定義する．

## evaluation.yaml

| Variable | Type | Description |
|---|---|---|
| `alignment` | string | 推定軌跡の座標合わせ．`none`は変換なし，`initial`は評価区間の最初の位置・姿勢を一致，`se3`は評価区間の位置を剛体変換で最小二乗合わせする．スケールは変更しない |
| `position_error_frame` | string | 位置誤差の成分を表す座標系．`world`，`gt_body`，`odom_body`から選ぶ |
| `linear_velocity_error_frame` | string | 並進速度誤差の成分を表す座標系．選択肢は同じ．各時間区間の中間姿勢を使用する |
| `angular_velocity_error_frame` | string | 角速度誤差の成分を表す座標系．選択肢は同じ．各時間区間の開始姿勢を使用する |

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
|  | `min_common_interval_fraction` | float | 任意．比較に必要な実評価区間の共通割合．`0`より大きく`1`以下．既定は`0.98` |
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

設定ファイルのキーはハイフンをアンダースコアに置き換えた名前とする．GTは`gt_csv`で指定する．設定内の相対GTパスは設定ファイルの場所を基準とし，CLIの相対パスは実行ディレクトリを基準とする．CLI指定を優先する．既存のlogger設定の`ground_truth.csv_path`も読み込める．

入力CSVの列：

```text
timestamp,p_w_b_x,p_w_b_y,p_w_b_z,q_w_b_x,q_w_b_y,q_w_b_z,q_w_b_w
```

位置はm，クォータニオンはbodyからworldへの回転を表す．GTは互換性のため`roll_deg,pitch_deg,yaw_deg`による姿勢入力にも対応する．欠損・非有限値・ゼロクォータニオン・重複または逆順の時刻はエラーとする．`auto`は絶対時刻の桁数に基づく推定であり，相対時刻では単位を明示する．時刻オフセットとセンサ外部パラメータの補正は事前に行う．

### Evaluation Rules

- 推定時刻のうち指定区間とGT範囲に含まれるサンプルを使用する．有効な推定姿勢が2点以上必要である．区間端の推定姿勢は新しく生成しない．
- GT位置は線形補間，GT姿勢はSLERPで補間する．外挿は行わない．
- `none`は共通world座標系を前提とする．`initial`は最初の評価姿勢を一致させる一定の剛体変換を適用する．`se3`は評価区間全体の位置に最小二乗の剛体位置合わせを行い，姿勢にも同じ回転を適用する．スケールは変更しない．直線上など回転が一意に定まらない軌跡では`se3`を拒否する．
- 位置誤差は推定−GT，姿勢誤差は`R_gt^-1 R_est`の回転角とする．オイラー角は表示にのみ使う．
- 速度と角速度は推定とGTで同じ時間区間から計算する．角速度は相対回転の回転ベクトルを区間時間で割り，world座標系に揃えて差を取る．大きなサンプル欠落の区間も区間平均として扱うため，入力の記録周期を確認する．
- 誤差の既定座標系は`gt_body`とする．位置は各姿勢時刻，速度誤差のbody変換は区間中点，角速度誤差のbody変換は区間始点の姿勢を用いる．速度・角速度CSVの代表時刻は区間中点とする．
- 統計はサンプル等重みで，平均，母標準偏差，MAE，RMSE，最大絶対値を保存する．位置・速度・角速度は各成分とノルム，姿勢は回転角を集計する．時間重み付けは行わない．
- ATE・RPE専用の指標は未実装である．位置合わせ方法を含め，実際の評価条件を併記して結果を比較する．

### Outputs

```text
attempt_001/evaluation/odom_001/
├── evaluation_config.yaml
├── metadata.json
├── pose_errors.csv
├── motion_errors.csv
├── statistics.csv
└── plots/                   # --plot指定時．statistics.svgを含む
```

`pose_errors.csv`は位置・姿勢誤差と推定・GTの位置および表示用オイラー角，`motion_errors.csv`は速度・角速度誤差とworld座標系の推定・GT値を含む．誤差列の座標系は`evaluation_config.yaml`と`statistics.csv`に記録する．`metadata.json`は入力パス・SHA-256・実評価区間・サンプル数・位置合わせ変換を保存する．既存の出力ディレクトリは上書きしない．再評価時は新しい保存先を指定する．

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
- `--plot`：各試行の誤差・統計表，比較グラフ，手法別・試行別統計表，group平均誤差時系列のSVGを追加保存する．
- `label`：一意な試行名であり，出力ディレクトリ名にも使用する．`/`，`\`，`.`，`..`は使用できない．
- `group`：手法名．同一手法の反復試行に同じ名前を指定する．
- `csv`：評価する推定軌跡CSV．各試行に`label`，`group`，`csv`を指定する．
- `trials[].estimate_time_unit`：試行の時間単位がバッチ共通の値と異なる場合に指定する．

対象一覧内の相対パスは対象一覧YAMLの場所を基準に解決する．全試行に共通の評価条件と評価区間を適用し，開始前にファイルの存在とラベルの重複を検査する．

各設定ファイルは新規の出力ディレクトリを使用する．別のSLAM設定を実行するときは，その設定固有の`output_dir`を指定する．異なるSLAMの結果をまとめて比較するときは，各出力先の`trials/<label>/`を`cli_compare.py`に渡す．

出力先の`trials/<label>/`に各試行の評価結果を保存し，2試行以上なら`comparison/`に試行別・手法別統計を自動保存する．1試行の場合は比較を省略する．解決済みの入力一覧を`batch_config.yaml`，バッチ共通の設定を`evaluation_settings.yaml`に，各試行で使用した時間単位を`trials/<label>/evaluation_config.yaml`に保存する．既存の出力先は上書きしない．途中で評価または比較に失敗した場合は停止し，それまでの結果を残すため，再実行には新しい出力先を指定する．

比較ではGTと評価条件の一致を確認し，実際の評価区間の共通部分が全試行を合わせた区間の指定割合以上であることを要求する．既定は全バッチ共通で98%とする．各試行の統計はその試行で評価できたサンプルから計算し，実際の区間と共通部分の割合を`comparison_metadata.json`に記録する．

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
- `--min-common-interval-fraction`：比較に必要な実評価区間の共通割合．既定は`0.98`．
- `trial_statistics.csv`：試行ごとの全統計量．
- `group_statistics.csv`：手法ごとの試行数，RMSEとMAEそれぞれの平均・母標準偏差・最小・最大．各試行を等重みで集計する．
- `comparison_metadata.json`：入力一覧と比較条件．`--plot`指定時は試行別RMSEの`comparison.svg`，全手法の`group_statistics.svg`，手法ごとの`trial_statistics_*.svg`も出力する．SVG内の数値は小数第3位に丸め，CSVには元の精度を残す．

`--plot`指定時は各groupの`group_timeseries_*_pose.svg`と`group_timeseries_*_motion.svg`も出力する．線はgroup内の平均誤差，帯は±1標準偏差である．さらに`comparison_timeseries_pose.svg`と`comparison_timeseries_motion.svg`に全groupの平均線を重ね，位置誤差の合成値・x/y/z成分・姿勢角誤差，速度誤差と角速度誤差の合成値・x/y/z成分を比較する．各成分の値は符号付きで，設定した誤差座標系に従う．比較図は全groupに共通する時間区間を使い，帯は各groupの図で確認できる．時刻はGT開始からの経過秒にそろえ，各試行の共通区間内でのみ線形補間する．元の試行間でサンプリング時刻や周期が異なる場合も，外挿は行わない．

`comparison_viewer.html`はブラウザーで直接開ける選択式の比較画面である．指標と表示するgroupを選び，±1標準偏差の帯を切り替えられる．選択中の図はSVGで保存できる．図の下には選択したgroupと指標に対応する試行数，RMSEとMAEそれぞれの平均・標準偏差・最小・最大を表示する．これらの評価値は`group_statistics.csv`から読み込み，各試行の評価区間で求めた統計をgroup内で等重みに集計した値である．表示を軽くするため，埋め込む時系列は各group・各種類で最大600点に間引く．CSVと固定SVGの計算結果は変更しない．HTMLは`--plot`または`--plots-only`で生成する．

既存の比較ディレクトリにSVGだけを追加する場合：

```bash
python3 slam_evaluation/cli_compare.py --output-dir results/multifloor_fastlio2/comparison --plots-only
```

GTの内容，評価設定，指標定義が異なる結果や，実評価区間の共通部分が指定割合未満の結果は比較を拒否する．複数手法を比較する際は同じ評価区間を設定する．サンプル数や内部の記録周期は一致を要求しないため，微分誤差の比較では周期の違いにも留意する．

### Tests

```bash
MPLCONFIGDIR=/tmp/slam-evaluation-mpl python3 -m unittest discover -s tests -v
```
