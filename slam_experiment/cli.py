#!/usr/bin/env python3
import argparse
from copy import deepcopy
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from slam_experiment.settings import compose_config, load_config
from slam_experiment.runner import ExperimentRunner


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Repeat SLAM + logger + rosbag experiments automatically."
    )
    parser.add_argument("--config", help="Existing experiment YAML configuration file.")
    parser.add_argument("--sensor", choices=("velodyne",), help="Sensor to use (default: velodyne).")
    parser.add_argument("--slam", choices=("fastlio2", "nvliom", "voxelmap"), help="SLAM to use.")
    parser.add_argument("--bag", choices=("longcorridor", "multifloor"), help="Bag to play.")
    parser.add_argument(
        "--augmentation", choices=("none", "spot", "geometry", "hybrid"),
        help="Point cloud augmentation (default: none).",
    )
    parser.add_argument(
        "--num-aug-points",
        type=int,
        nargs="+",
        help="Run augmentation point counts in the given order; repeat applies to each value.",
    )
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
    args = parser.parse_args(argv)

    if args.repeat is not None and args.repeat <= 0:
        parser.error("--repeat must be greater than 0")
    if args.num_aug_points is not None:
        if any(value <= 0 for value in args.num_aug_points):
            parser.error("--num-aug-points values must be greater than 0")
        if len(set(args.num_aug_points)) != len(args.num_aug_points):
            parser.error("--num-aug-points values must be unique")

    if args.config:
        if any(value is not None for value in
               (args.sensor, args.slam, args.bag, args.augmentation)):
            parser.error("--config cannot be combined with selection options")
        config = load_config(args.config)
    else:
        if not args.slam or not args.bag:
            parser.error("--slam and --bag are required when --config is omitted")
        try:
            config = compose_config(
                sensor=args.sensor or "velodyne",
                slam=args.slam,
                bag=args.bag,
                augmentation=args.augmentation or "none",
            )
        except ValueError as exc:
            parser.error(str(exc))
    if args.num_aug_points is None:
        runner = ExperimentRunner(config, repeat_override=args.repeat, dry_run=args.dry_run)
        return runner.run()

    preprocess = config.get("preprocess", {})
    if not preprocess.get("command") or not preprocess.get("node_name"):
        parser.error("--num-aug-points requires augmentation with a preprocess command and node_name")
    if not isinstance(preprocess.get("params", {}), dict):
        parser.error("preprocess.params must be a mapping")

    for value in args.num_aug_points:
        condition = deepcopy(config)
        condition["preprocess"].setdefault("params", {})["num_aug_points"] = value
        name = config["experiment"].get("name", "experiment")
        condition["experiment"]["name"] = f"{name}_num_aug_points_{value}"
        print(f"[num_aug_points={value}]")
        runner = ExperimentRunner(condition, repeat_override=args.repeat, dry_run=args.dry_run)
        result = runner.run()
        if result != 0:
            print(f"Stopping: num_aug_points={value} did not reach the success target.")
            return result
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
