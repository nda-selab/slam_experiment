"""Absolute pose errors sampled and aligned on a GT-anchored time grid."""
import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation

from .alignment import align
from .io import Trajectory
from .metrics import compute_pose_errors
from .synchronization import interpolate


APE_DEFAULTS = dict(ape_step_sec=0.1, ape_max_gap_sec=1.0)
APE_METRICS = [f'position_{axis}_error' for axis in 'xyz'] + [
    'position_error_norm', 'attitude_angle_error']


def validate_ape_settings(config):
    for key in APE_DEFAULTS:
        value = config[key]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not np.isfinite(value) or value <= 0):
            raise ValueError(f'{key} must be a finite positive number')


def sample_ape(estimate, gt, config):
    """Save unaligned interpolated poses so comparisons can fit common times."""
    validate_ape_settings(config)
    step, max_gap = config['ape_step_sec'], config['ape_max_gap_sec']
    origin = float(gt.time[0])
    estimate, gt = [Trajectory(t.time - origin, t.position, t.rotation, t.time_unit)
                    for t in (estimate, gt)]
    lower, upper = config['time_min'], config['time_max']
    if any(bound is not None and not np.isfinite(bound) for bound in (lower, upper)):
        raise ValueError('Evaluation bounds must be finite')
    if lower is not None and upper is not None and lower >= upper:
        raise ValueError('time_min must be smaller than time_max')
    start = max(estimate.time[0], gt.time[0], lower if lower is not None else -np.inf)
    end = min(estimate.time[-1], gt.time[-1], upper if upper is not None else np.inf)
    tolerance = max(1e-10, abs(np.spacing(origin)) * 2)
    if step <= tolerance:
        raise ValueError('APE step must exceed the input timestamp precision')
    indices = np.arange(int(np.ceil((start - tolerance) / step)),
                        int(np.floor((end + tolerance) / step)) + 1, dtype=np.int64)
    time = np.clip(indices * step, start, end)
    candidate_count = len(indices)
    valid = np.ones(candidate_count, dtype=bool)
    segments = np.zeros(candidate_count, dtype=np.int64)
    for trajectory in (estimate, gt):
        gaps = np.diff(trajectory.time) > max_gap + tolerance
        left, right = trajectory.time[:-1][gaps], trajectory.time[1:][gaps]
        # Exact source samples are usable; only the interiors of long gaps fail.
        overlapping = (np.searchsorted(left, time - tolerance, side='left')
                       - np.searchsorted(right, time + tolerance, side='right'))
        valid &= overlapping == 0
        segments += np.searchsorted(right, time + tolerance, side='right')
    indices, time = indices[valid], time[valid]
    if not len(indices):
        raise ValueError('No valid APE samples: check evaluation bounds, ape_step_sec '
                         'and ape_max_gap_sec against the input timestamps')
    data = pd.DataFrame({'grid_index': indices, 'timestamp': origin + time,
                         'segment_id': segments[valid]})
    for label, trajectory in (('est', estimate), ('gt', gt)):
        sampled = interpolate(trajectory, time)
        for i, axis in enumerate('xyz'):
            data[f'position_{axis}_{label}'] = sampled.position[:, i]
        for i, axis in enumerate('xyzw'):
            data[f'quaternion_{axis}_{label}'] = sampled.rotation.as_quat()[:, i]
    metadata = dict(grid_origin_s=origin, step_sec=step, max_gap_sec=max_gap,
                    candidate_point_count=candidate_count, valid_point_count=len(data),
                    excluded_gap_point_count=int((~valid).sum()),
                    valid_fraction=len(data) / candidate_count,
                    start_s=float(data.timestamp.iloc[0]), end_s=float(data.timestamp.iloc[-1]),
                    statistics_weighting='uniform_time_grid',
                    interpolation='linear_position_slerp_rotation',
                    gap_policy='reject_interpolation_inside_source_gap')
    return data, metadata


def evaluate_ape_samples(samples, config):
    """Fit and score only the supplied times, using quaternions rather than Euler angles."""
    trajectories = [Trajectory(samples.timestamp.to_numpy(),
                               samples[[f'position_{a}_{label}' for a in 'xyz']].to_numpy(),
                               Rotation.from_quat(samples[[f'quaternion_{a}_{label}'
                                                           for a in 'xyzw']].to_numpy()))
                    for label in ('est', 'gt')]
    estimate, gt = trajectories
    aligned, transform = align(estimate, gt, config['alignment'])
    pose = compute_pose_errors(aligned, gt, config)
    pose.insert(0, 'grid_index', samples.grid_index.to_numpy())
    pose.insert(2, 'segment_id', samples.segment_id.to_numpy())
    return pose, transform
