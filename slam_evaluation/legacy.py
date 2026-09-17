"""Compatibility path for GT-free rate analysis."""
import pandas as pd
from slam_logger.rate_calculator import calculate_rates


def evaluate_without_gt(args):
    odom = pd.read_csv(args.odom_csv)
    rates, angles, gt_pose = calculate_rates(odom)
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

