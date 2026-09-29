#!/usr/bin/env python3
"""Evaluate one saved trajectory against GT, without ROS."""
import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slam_evaluation.evaluator import evaluate, load_settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('odom_csv', type=Path)
    parser.add_argument('--config', help='Evaluation YAML or legacy logger YAML')
    parser.add_argument('--gt', help='Ground truth CSV; overrides config')
    parser.add_argument('--output-dir', type=Path, help='New directory; default: data/../evaluation/<CSV stem>')
    parser.add_argument('--plot', action='store_true')
    for name in ('estimate-time-unit', 'gt-time-unit'):
        parser.add_argument('--' + name, choices=['s', 'ms', 'us', 'ns', 'auto'])
    for name in ('time-min', 'time-max'):
        parser.add_argument('--' + name, type=float, help='Seconds from GT start; applies to statistics and plots')
    parser.add_argument('--alignment', choices=['none', 'initial', 'se3'])
    for name, help_text in (
            ('ape-step-sec', 'APE evaluation grid spacing in seconds (default: 0.1)'),
            ('ape-max-gap-sec', 'Maximum source sample gap for APE interpolation (default: 1.0)'),
            ('rpe-delta-sec', 'RPE interval duration in seconds (default: 1.0)'),
            ('rpe-step-sec', 'RPE start-time grid spacing in seconds (default: 0.1)'),
            ('rpe-max-gap-sec', 'Maximum source sample gap within an RPE window (default: 1.0)')):
        parser.add_argument('--' + name, type=float, help=help_text)
    for name in ('position-error-frame', 'linear-velocity-error-frame', 'angular-velocity-error-frame'):
        parser.add_argument('--' + name, choices=['world', 'gt_body', 'odom_body'])
    args = parser.parse_args()
    try:
        config = load_settings(args.config)
        for key in config:
            value = getattr(args, 'gt' if key == 'gt_csv' else key, None)
            if value is not None:
                config[key] = value
        if not config['gt_csv']:
            restricted = ('output_dir', 'time_min', 'time_max', 'alignment', 'estimate_time_unit',
                          'gt_time_unit', 'position_error_frame', 'linear_velocity_error_frame',
                          'angular_velocity_error_frame', 'rpe_delta_sec', 'rpe_step_sec',
                          'rpe_max_gap_sec', 'ape_step_sec', 'ape_max_gap_sec')
            legacy_config = args.config and 'odometry' in yaml.safe_load(Path(args.config).read_text())
            if any(getattr(args, key) is not None for key in restricted) or (args.config and not legacy_config):
                raise ValueError('GT is required for evaluation options; use --gt or gt_csv in config')
            from slam_evaluation.legacy import evaluate_without_gt
            evaluate_without_gt(args)
            return
        output = args.output_dir or args.odom_csv.resolve().parent.parent / 'evaluation' / args.odom_csv.stem
        pose, motion, statistics, metadata = evaluate(args.odom_csv, output, config)
        if args.plot:
            from slam_evaluation.plotter import plot_errors
            plot_errors(pose, motion, statistics, output / 'plots', metadata['gt_start_s'])
        print(f'Saved evaluation: {output}')
    except (ValueError, OSError, KeyError) as error:
        parser.exit(2, f'Error: {error}\n')


if __name__ == '__main__':
    main()
