#!/usr/bin/env python3
"""Compare saved trial metrics with matching GT, intervals and evaluation settings."""
import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from slam_evaluation.comparison import MIN_COMMON_INTERVAL_FRACTION, compare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evaluations', nargs='*', type=Path)
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--labels', nargs='+', help='Unique trial labels, in input order')
    parser.add_argument('--groups', nargs='+', help='Method names, in input order; repeat for repeated trials')
    parser.add_argument('--plot', action='store_true')
    parser.add_argument('--plots-only', action='store_true',
                        help='Render SVGs from an existing comparison directory')
    parser.add_argument('--min-common-interval-fraction', type=float,
                        default=MIN_COMMON_INTERVAL_FRACTION,
                        help='Minimum shared fraction of intervals, APE times and RPE pairs (default: 0.98)')
    parser.add_argument("--comparison-mode", choices=("common", "per_trial"), default="common",
                        help="Use common valid samples or preserve each trial evaluation")
    args = parser.parse_args()
    if args.plots_only and args.evaluations:
        parser.error('--plots-only does not take evaluation directories')
    if not args.plots_only and not args.evaluations:
        parser.error('at least two evaluation directories are required')
    try:
        if args.plots_only:
            from slam_evaluation.plotter import plot_comparison
            trials = pd.read_csv(args.output_dir / 'trial_statistics.csv')
            plot_comparison(trials, args.output_dir)
            print(f'Saved comparison plots: {args.output_dir}')
            return
        trials, _ = compare(args.evaluations, args.output_dir, args.labels, args.groups,
                            args.min_common_interval_fraction, comparison_mode=args.comparison_mode)
        if args.plot:
            from slam_evaluation.plotter import plot_comparison
            plot_comparison(trials, args.output_dir)
        print(f'Saved comparison: {args.output_dir}')
    except (ValueError, OSError, KeyError) as error:
        parser.exit(2, f'Error: {error}\n')


if __name__ == '__main__':
    main()
