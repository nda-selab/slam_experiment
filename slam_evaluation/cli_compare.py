#!/usr/bin/env python3
"""Compare saved trial metrics with matching GT, intervals and evaluation settings."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from slam_evaluation.comparison import MIN_COMMON_INTERVAL_FRACTION, compare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evaluations', nargs='+', type=Path)
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--labels', nargs='+', help='Unique trial labels, in input order')
    parser.add_argument('--groups', nargs='+', help='Method names, in input order; repeat for repeated trials')
    parser.add_argument('--plot', action='store_true')
    parser.add_argument('--min-common-interval-fraction', type=float,
                        default=MIN_COMMON_INTERVAL_FRACTION,
                        help='Minimum shared fraction of actual evaluation intervals (default: 0.98)')
    args = parser.parse_args()
    try:
        trials, _ = compare(args.evaluations, args.output_dir, args.labels, args.groups,
                            args.min_common_interval_fraction)
        if args.plot:
            from slam_evaluation.plotter import plot_comparison
            plot_comparison(trials, args.output_dir)
        print(f'Saved comparison: {args.output_dir}')
    except (ValueError, OSError, KeyError) as error:
        parser.exit(2, f'Error: {error}\n')


if __name__ == '__main__':
    main()
