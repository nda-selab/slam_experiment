# slam_experiment

ROS1でセンサ処理，SLAM，Odometry記録，rosbag再生を制御し，同一条件の実験を反復するツールである．保存した軌跡はROSを起動せずに評価・比較できる．

---

## Environment

| Item | Details |
|---|---|
| OS | Ubuntu 20.04 LTS |
| ROS | ROS Noetic |
| Python | Python 3.8 |

外部のSLAM・センサ処理パッケージとrosbagデータは別途準備する．

---

## Installation

```bash
git clone git@github.com:nda-selab/slam_experiment.git
cd slam_experiment
python3 -m pip install -e .
```

評価・描画機能には`python3 -m pip install -e '.[evaluation]'`，loggerのリソース監視には`python3 -m pip install -e '.[monitor]'`を使用する．ROS Noeticの`rospy`と`nav_msgs`はROS環境から利用できるようにする．

---

## Components

| フォルダ | 役割 |
|---|---|
| [slam_experiment](slam_experiment/README.md) | 共通・条件別YAML，実験の起動と反復制御 |
| [slam_logger](slam_logger/README.md) | SLAM別YAML，Odometry記録と任意の監視 |
| [slam_evaluation](slam_evaluation/README.md) | 評価YAML，単一・一括評価と結果比較 |
| `tests/` | 各機能のテスト |

各機能の`config/`には設定例を置き，実装とCLIは同じパッケージ内で管理する．

---

## Quick Start

リポジトリのルートから実行する．設定内のROSワークスペースとbagファイルのパスは実行環境に合わせて変更する．

```bash
python3 slam_experiment/cli.py --config slam_experiment/config/longcorridor_fastlio2.yaml --dry-run
python3 slam_experiment/cli.py --config slam_experiment/config/longcorridor_fastlio2.yaml
```

インストール後は`slam-experiment`コマンドも使用できる．loggerの単独起動と保存済み軌跡の評価・比較は各機能のREADMEを参照する．

---

## Tests

```bash
MPLCONFIGDIR=/tmp/slam-evaluation-mpl python3 -m unittest discover -s tests -v
```
