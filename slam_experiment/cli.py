#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from slam_experiment.settings import load_config
from slam_experiment.runner import ExperimentRunner


def main():
    parser = argparse.ArgumentParser(
        description="Repeat SLAM + logger + rosbag experiments automatically."
    )
    parser.add_argument("--config", required=True, help="Experiment YAML configuration file.")
    parser.add_argument(
        "--repeat",
        type=int,
        default=None,
        help="Override experiment.required_successes.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands without starting processes.",
    )
    args = parser.parse_args()

    if args.repeat is not None and args.repeat <= 0:
        parser.error("--repeat must be greater than 0")

    config = load_config(args.config)
    runner = ExperimentRunner(config, repeat_override=args.repeat, dry_run=args.dry_run)
    return runner.run()


if __name__ == "__main__":
    raise SystemExit(main())
