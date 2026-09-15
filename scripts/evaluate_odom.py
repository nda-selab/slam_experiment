#!/usr/bin/env python3
"""Compute velocity and Euler angle rates from a completed odom CSV; optionally compare GT."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from slam_logger.config import load_config
from slam_logger.ground_truth import GroundTruth
from slam_logger.rate_calculator import calculate_rates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('odom_csv', type=Path)
    parser.add_argument('--config', help='YAML config with optional ground_truth.csv_path')
    parser.add_argument('--gt', help='Override ground truth CSV (nanosecond timestamps)')
    parser.add_argument('--plot', action='store_true', help='Also create a 9 x 2 PNG figure')
    args = parser.parse_args()
    cfg = load_config(args.config) if args.config else {}
    gt_path = args.gt or cfg.get('ground_truth', {}).get('csv_path')
    gt = GroundTruth(gt_path) if gt_path else None
    odom = pd.read_csv(args.odom_csv)
    rates, angles, gt_pose = calculate_rates(odom, gt)
    stem = args.odom_csv.stem
    suffix = stem[5:] if stem.startswith('odom_') else stem
    output = args.odom_csv.with_name('rate_error_' + suffix + '.csv')
    rates.to_csv(output, index=False)
    print('Saved {}'.format(output))
    if args.plot:
        from slam_logger.plotter import save_plot
        image = args.odom_csv.with_name('trajectory_' + suffix + '.png')
        save_plot(odom, rates, angles, gt_pose, image)
        print('Saved {}'.format(image))


if __name__ == '__main__':
    main()
