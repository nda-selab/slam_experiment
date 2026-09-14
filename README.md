# slam_experiment

SLAM，slam_logger，rosbag再生を順次起動し，同一条件の実験を自動反復するためのROS1向け実験制御ツール．

## Requirements

- Ubuntu 20.04 LTS
- ROS Noetic
- Python 3.8
- PyYAML
- 既存の`slam_logger`

## Dry Run

```bash
python3 scripts/run_experiment.py \
  --config config/longcorridor_fastlio2.yaml \
  --dry-run
```

- `--config`：実験条件を記述したYAMLファイルを指定
- `--dry-run`：プロセスを実際には起動せず，実行予定コマンドのみ確認

## Run

```bash
python3 scripts/run_experiment.py \
  --config config/longcorridor_fastlio2.yaml
```

正常な実験データ数を一時的に変更する場合：

```bash
python3 scripts/run_experiment.py \
  --config config/longcorridor_fastlio2.yaml \
  --repeat 3
```

- `--repeat 3`：YAMLの`required_successes`を上書きし，正常試行を3回取得
