"""Reproducible single-trial evaluation and configuration handling."""
import hashlib
import json
from pathlib import Path

import yaml

from .alignment import align
from .io import load_trajectory
from .metrics import compute_errors
from .statistics import summarize
from .synchronization import synchronize

DEFAULTS = dict(gt_csv=None, estimate_time_unit='s', gt_time_unit='ns', time_min=None,
                time_max=None, alignment='none', position_error_frame='gt_body',
                linear_velocity_error_frame='gt_body', angular_velocity_error_frame='gt_body')


def load_settings(path=None):
    config = dict(DEFAULTS)
    if path:
        path = Path(path).expanduser().resolve()
        document = yaml.safe_load(path.read_text())
        if not isinstance(document, dict):
            raise ValueError('Configuration must be a YAML mapping')
        # Retain support for existing logger configurations.
        if 'odometry' in document or 'ground_truth' in document:
            supplied = {'gt_csv': document.get('ground_truth', {}).get('csv_path')}
        else:
            supplied = document
        unknown = set(supplied) - set(DEFAULTS)
        if unknown:
            raise ValueError(f'Unknown evaluation settings: {sorted(unknown)}')
        config.update(supplied)
        if config['gt_csv']:
            gt = Path(config['gt_csv']).expanduser()
            config['gt_csv'] = str((path.parent / gt).resolve())
    return config


def fingerprint(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def evaluate(odom_path, output, config):
    config = {**DEFAULTS, **config}
    if not config['gt_csv']:
        raise ValueError('Ground truth is required for trajectory evaluation')
    odom_path = Path(odom_path).expanduser().resolve()
    gt_path = Path(config['gt_csv']).expanduser().resolve()
    config['gt_csv'] = str(gt_path)
    estimate = load_trajectory(odom_path, config['estimate_time_unit'])
    gt = load_trajectory(gt_path, config['gt_time_unit'], allow_euler=True)
    original_count = len(estimate.time)
    selected, truth = synchronize(estimate, gt, config['time_min'], config['time_max'])
    selected, transform = align(selected, truth, config['alignment'])
    pose, motion = compute_errors(selected, truth, config)
    statistics = summarize(pose, motion, config)
    config['estimate_time_unit'] = estimate.time_unit
    config['gt_time_unit'] = gt.time_unit
    metadata = dict(schema_version=1, estimate_csv=str(odom_path), gt_csv=str(gt_path),
                    estimate_sha256=fingerprint(odom_path), gt_sha256=fingerprint(gt_path),
                    input_pose_count=original_count, evaluated_pose_count=len(pose),
                    excluded_pose_count=original_count - len(pose), motion_interval_count=len(motion),
                    gt_start_s=float(gt.time[0]), start_s=float(selected.time[0]), end_s=float(selected.time[-1]),
                    alignment_transform=transform, statistics_weighting='samples',
                    velocity_error_frame_time='interval_midpoint',
                    angular_velocity_error_frame_time='interval_start')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    pose.to_csv(output / 'pose_errors.csv', index=False)
    motion.to_csv(output / 'motion_errors.csv', index=False)
    statistics.to_csv(output / 'statistics.csv', index=False)
    (output / 'evaluation_config.yaml').write_text(yaml.safe_dump(config, sort_keys=False))
    (output / 'metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    return pose, motion, statistics, metadata
