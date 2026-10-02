# 実験制御

CLIでセンサ・SLAM・bag・拡張法を選び，共通・センサ・SLAM・bag・前処理の設定を組み立てる．個別の設定YAMLを使う場合は`--config`で指定する．`includes`は順番に統合し，`ros.setup_scripts`は順に連結して重複を除く．

## Usage

以下のコマンドはリポジトリのルートで実行する．

### Dry Run

```bash
python3 slam_experiment/cli.py \
  --sensor velodyne --slam fastlio2 --bag longcorridor \
  --dry-run
```

- `--slam`，`--bag`：CLI選択で実行する場合は必須
- `--config`：独自の実験YAMLを使う場合に指定．選択オプションとは併用しない
- `--dry-run`：実験用プロセスを起動せず，展開後のコマンドとROS設定を表示

**Dry Runでも結果ディレクトリ，`metadata.yaml`，`summary.csv`を作成する．** また，指定されたsetupスクリプトを実際に読み込むため，ROS環境が必要である．各試行は`status: success`，`reason: dry_run`として記録されるが，実験の成功を確認するものではない．

### Run

```bash
python3 slam_experiment/cli.py \
  --slam fastlio2 --bag longcorridor
```

AugSLAM の Spot を加えた例：

```bash
python3 slam_experiment/cli.py \
  --sensor velodyne --slam fastlio2 --bag longcorridor \
  --augmentation spot
```

AugSLAM のワークスペースをビルドし，`config/preprocess/`に指定された `~/ws_preprocess/ws_augslam/devel/setup.bash` が存在することを確認する．

成功試行の目標数を一時的に変更する場合：

```bash
python3 slam_experiment/cli.py \
  --slam fastlio2 --bag longcorridor \
  --repeat 3
```

- `--repeat 3`：YAMLの`experiment.required_successes`を上書きし，成功試行3回を目標に実行（正の整数のみ）

### 拡張点数の自動切り替え

`num_aug_points`を1〜5に切り替え，各値で成功試行5回を目標に順番に実行する例：

```bash
python3 slam_experiment/cli.py \
  --slam fastlio2 --bag longcorridor \
  --augmentation spot \
  --num-aug-points 1 2 3 4 5 \
  --repeat 5
```

- `--num-aug-points`：重複しない正の整数を1個以上指定し，指定順に実行する．`spot`，`geometry`，`hybrid`で使用できる
- `nn`は最近傍点との中点を対象点あたり最大1点生成し，`num_aug_points`を使用しない．`--augmentation nn`と`--num-aug-points`の併用は実験開始前にエラーとする．`--config`で`rosrun augslam cloud_augmenter_nn`を指定した場合も同様である
- `--repeat`：各値での成功試行の目標数．省略時は`experiment.required_successes`を使用する．上記の例では合計25回の成功試行を目標とする
- 各試行でパラメータYAMLを読み込んだ後，ROSパラメータ`num_aug_points`を上書きして前処理ノードを起動する．元のYAMLは変更しない
- 成功数・失敗数は値ごとに数える．ある値で失敗数が`max_failures`を超えた場合，全体を終了コード`1`で停止し，次の値は実行しない
- `--dry-run`と併用して各値のコマンドを確認できる．`--config`との併用も可能だが，`preprocess.command`と`preprocess.node_name`の設定が必要である
- 省略時は従来どおり設定YAMLの値で実行する．拡張なしでは指定できない

結果の保存先は`<result_root>/<experiment.name>_num_aug_points_<値>/<YYYYMMDD_HHMMSS>/`となる．各試行の`metadata.yaml`と各条件の`summary.csv`に`num_aug_points`を記録する．

### Geometryのdir_sigma_rel感度解析

`num_aug_points`を1に固定し，`dir_sigma_rel`を切り替えて各値で成功試行5回を目標に実行する例：

```bash
python3 slam_experiment/cli.py \
  --slam fastlio2 --bag longcorridor \
  --augmentation geometry \
  --num-aug-points 1 \
  --dir-sigma-rel 0.00025 0.0005 0.001 0.002 0.004 \
  --repeat 5
```

- `--dir-sigma-rel`：重複しない有限の正の数を1個以上指定し，指定順に実行する．geometry専用であり，0，負数，NaN，Infは指定できない
- `--num-aug-points`：併用時は固定値を1個だけ指定する．省略時は設定YAMLの拡張点数を使用する
- `--repeat`：各値での成功試行の目標数．上記の例は合計25回の成功を目標とし，失敗時の再試行は別途加わる．ある値で失敗数が`max_failures`を超えると次の値へ進まず終了コード`1`で停止する
- 各試行でパラメータYAMLを読み込んだ後，`dir_sigma_rel`と指定した拡張点数をROSパラメータとして上書きする．元のYAMLは変更しない
- `--dry-run`でコマンドと保存内容を確認できる．`--config`との併用では，`preprocess.command`を`[rosrun, augslam, cloud_augmenter_geometry]`とし，`preprocess.node_name`を指定する

上記の保存先は`<result_root>/longcorridor_fastlio2_augslam_geometry_num_aug_points_1_dir_sigma_rel_<値>/<YYYYMMDD_HHMMSS>/`となる．`--num-aug-points`を省略すると，ディレクトリ名の`_num_aug_points_<値>`も省略する．各試行の`metadata.yaml`と各条件の`summary.csv`に`dir_sigma_rel`を記録する．`num_aug_points`もCLIまたは`preprocess.params`で指定した場合に記録する．

`dir_sigma_rel`は変位の標準偏差を「係数 × 元点までの距離」で決める．感度解析では拡張点数，bag，再生速度，SLAM設定を揃え，成功試行のATE・RPEと失敗数を比較する．乱数シードは既存設定を引き継ぐため，自動生成を使用する場合は試行間の乱数によるばらつきも含まれる．

---

## Execution Flow

1. 設定を読み込み，結果保存先を作成し，`ros.setup_scripts`を順番に読み込む．2本目以降には`--extend`を付ける．
2. ROS masterを確認し，未起動なら`roscore`を起動する．`/use_sim_time`を設定する．付属設定では`true`とし，rosbagを`--clock`付きで再生する．
3. センサ処理 → 前処理 → SLAM → loggerの順に起動し，それぞれ指定時間だけプロセスの生存を確認してからrosbagを再生する．`sensor`と`preprocess`は省略可能である．
4. プロセスの途中終了，rosbagの終了コード，再生時間上限を監視する．
5. bagを停止し，正常終了時は指定時間だけ残処理を待つ．その後，SLAM → 前処理 → センサ処理 → logger → 自分で起動したroscoreの順に停止する．SLAM停止後にはlogger用の待機時間を設ける．
6. 試行結果を記録して次の試行へ進む．loggerは各試行の`data/`へ直接保存する．

既存のROS masterは終了時に停止しない．プロセス停止はグループ単位で`SIGINT`を送り，終了しなければ`SIGTERM`，`SIGKILL`へ移行する．

### 成功・終了条件

- rosbagが終了コード0で終了し，監視中とbag終了後の待機中にセンサ処理・前処理・SLAM・loggerの終了を検出せず，Odometry異常通知がなければ成功とする．**軌跡の精度や地図の品質，出力ファイルの存在は検証しない．**
- 付属loggerはOdometryの移動速度・回転速度の超過，NaN/Inf，無効なクォータニオンを監視する．異常時は試行を停止し，`failed`として同じ条件で再試行する．bag終了後の待機中とlogger停止後にも異常通知を確認する．設定方法は[Odometry記録](../slam_logger/README.md)を参照する
- 成功数が`required_successes`に達するか，失敗数が`max_failures`を超えるまで繰り返す．`max_failures: 5`では6回目の失敗で打ち切る．
- `experiment.max_bag_duration_s`はrosbag起動後の時間上限である．`null`では制限しない．
- 目標達成時の終了コードは`0`，反復終了時に未達成なら`1`である．

---

## Results

結果は`<result_root>/<experiment.name>/<YYYYMMDD_HHMMSS>/`に保存する．付属設定の`result_root`は`~/Evaluation/experiment_results`である．

```text
<session>/
├── summary.csv
├── attempt_001/
│   ├── metadata.yaml
│   ├── sensor.log       # sensorを起動した場合
│   ├── preprocess.log   # preprocessを起動した場合
│   ├── slam.log
│   ├── logger.log
│   ├── rosbag.log
│   ├── roscore.log      # roscoreを起動した場合
│   └── data/            # loggerが起動すると作成
└── attempt_002/
    └── ...
```

- `summary.csv`：試行番号，目標成功番号，状態，終了理由，開始・終了時刻，所要時間，試行ディレクトリ．`preprocess.params`に指定した`num_aug_points`と`dir_sigma_rel`も記録する
- `metadata.yaml`：実行コマンド，設定元のパス，待機時間，状態，終了理由，終了コードなど
- `odometry_failure.yaml`：Odometry異常時のみ試行ディレクトリ直下に保存．詳細を`metadata.yaml`の`odometry_failure`にも転記し，`summary.csv`の`reason`には`odometry_linear_speed`，`odometry_angular_speed`，`odometry_nonfinite_pose_or_timestamp`，`odometry_invalid_quaternion`のいずれかを記録する
- `*.log`：各プロセスの標準出力と標準エラー
- `data/`：同梱loggerが直接保存する`odom_001.csv`と任意の監視CSV．各試行が独立したディレクトリを使用する．

従来の設定向けに`logger.collect_from`と`collect_patterns`によるコピー回収も利用できる．付属設定では使用しない．

---
