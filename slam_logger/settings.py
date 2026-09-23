from pathlib import Path

import yaml

from .odom_health import validate_health_config


def load_config(path):
    path = Path(path).expanduser().resolve()
    with path.open(encoding='utf-8') as stream:
        config = yaml.safe_load(stream)
    if not isinstance(config, dict):
        raise ValueError('Config must be a YAML mapping: {}'.format(path))
    config['odometry_health'] = validate_health_config(config.get('odometry_health', {}))

    odom = config.get('odometry', {})
    monitor = config.get('resource_monitor', {})
    end = config.get('bag_end_detector', {})
    gt = config.get('ground_truth', {})
    if not isinstance(odom, dict) or not isinstance(monitor, dict) or not isinstance(end, dict) or not isinstance(gt, dict):
        raise ValueError('Each config section must be a YAML mapping')
    if not odom.get('topic'):
        raise ValueError('odometry.topic is required')
    if monitor.get('enabled', False) and not monitor.get('node_name'):
        raise ValueError('resource_monitor.node_name is required when enabled')
    if end.get('enabled', False) and not end.get('cloud_topic'):
        raise ValueError('bag_end_detector.cloud_topic is required when enabled')
    if float(monitor.get('sampling_hz', 1.0)) <= 0 or float(end.get('check_period_s', 0.5)) <= 0:
        raise ValueError('Sampling rate and check period must be positive')
    for key in ('cloud_quiet_time_s', 'odom_quiet_time_s', 'clock_quiet_time_s'):
        if float(end.get(key, 2.0)) <= 0:
            raise ValueError('{} must be positive'.format(key))

    output_dir = Path(odom.get('output_dir', '../csv')).expanduser()
    odom['output_dir'] = str((path.parent / output_dir).resolve()) if not output_dir.is_absolute() else str(output_dir)
    if gt.get('csv_path'):
        csv_path = Path(gt['csv_path']).expanduser()
        gt['csv_path'] = str((path.parent / csv_path).resolve()) if not csv_path.is_absolute() else str(csv_path)
    return config
