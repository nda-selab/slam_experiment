#!/usr/bin/env python3
"""Record odometry from one ROS1 SLAM trial. Run with Python 3 in a sourced ROS1 shell."""
import argparse
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import rospy

from slam_logger.settings import load_config
from slam_logger.odom_logger import OdometryLogger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, help='Path to logger YAML')
    parser.add_argument('--output-dir', help='Override odometry.output_dir for this trial')
    args = parser.parse_args()
    cfg = load_config(args.config)
    odom_cfg = cfg['odometry']
    if args.output_dir:
        odom_cfg['output_dir'] = str(Path(args.output_dir).expanduser().resolve())

    rospy.init_node('slam_odometry_logger')
    wall_start = time.time()
    logger = OdometryLogger(odom_cfg['topic'], odom_cfg['output_dir'], odom_cfg.get('flush_every', 1),
                            health_config=cfg['odometry_health'])
    suffix = logger.path.stem.split('_')[-1]
    output_dir = logger.path.parent

    monitor = None
    monitor_cfg = cfg.get('resource_monitor', {})
    if monitor_cfg.get('enabled', False):
        from slam_logger.resource_monitor import ResourceMonitor
        monitor = ResourceMonitor(monitor_cfg['node_name'], float(monitor_cfg.get('sampling_hz', 1.0)),
                                  output_dir / ('slam_resource_monitor_' + suffix + '.csv'), wall_start)

    perf_cfg = cfg.get('odometry_performance', {})
    if perf_cfg.get('enabled', False):
        from slam_logger.odom_performance import OdometryPerformanceMonitor
        OdometryPerformanceMonitor(odom_cfg['topic'], output_dir / ('odom_perf_' + suffix + '.csv'))

    detector = None
    end_cfg = cfg.get('bag_end_detector', {})
    if end_cfg.get('enabled', False):
        from slam_logger.bag_end_detector import BagEndDetector
        detector = BagEndDetector(end_cfg, logger)

    if monitor is not None or detector is not None or perf_cfg.get('enabled', False):
        def write_summary():
            sample = logger.snapshot()
            elapsed = time.time() - wall_start
            cpu = monitor.cpu_total if monitor is not None else 0.0
            cloud_elapsed = 0.0
            if detector is not None and detector.cloud_first is not None and sample['last_wall'] is not None:
                cloud_elapsed = sample['last_wall'] - detector.cloud_first
            raw_cloud_first = detector.raw_cloud_first if detector is not None else None
            raw_cloud_elapsed = None
            if raw_cloud_first is not None and sample['last_wall'] is not None:
                raw_cloud_elapsed = sample['last_wall'] - raw_cloud_first
            summary = {'wall_elapsed_s': elapsed, 'cpu_time_total_s': cpu,
                       'cpu_time_per_wall_s': cpu / elapsed if elapsed > 1e-6 else 0.0,
                       'odom_samples': sample['count'], 'odom_hz_mean': sample['mean_hz'],
                       'rss_mb_peak': monitor.rss_peak if monitor is not None else 0.0,
                       'cloud_to_last_odom_s': cloud_elapsed,
                       'raw_cloud_first_wall_s': raw_cloud_first,
                       'raw_cloud_to_last_odom_s': raw_cloud_elapsed}
            with (output_dir / ('summary_runtime_' + suffix + '.csv')).open('x', newline='', encoding='utf-8') as stream:
                writer = csv.DictWriter(stream, fieldnames=summary)
                writer.writeheader()
                writer.writerow(summary)
        rospy.on_shutdown(write_summary)

    rospy.loginfo('Recording %s -> %s', odom_cfg['topic'], logger.path)
    rospy.spin()


if __name__ == '__main__':
    main()
