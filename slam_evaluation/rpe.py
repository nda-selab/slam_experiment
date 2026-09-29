"""Relative pose errors on a GT-anchored, fixed-time grid."""
import numpy as np
import pandas as pd

from .io import Trajectory
from .synchronization import interpolate


RPE_COMPONENT_UNITS = {
    f'rpe_{name}_{axis}_error': unit
    for name, unit in [('translation', 'm'), ('rotation_vector', 'deg'),
                       ('translation_rate', 'm/s'), ('rotation_vector_rate', 'deg/s')]
    for axis in 'xyz'
}
RPE_UNITS = {
    'rpe_translation_error': 'm',
    'rpe_rotation_error': 'deg',
    'rpe_translation_rate_error': 'm/s',
    'rpe_rotation_rate_error': 'deg/s',
    **RPE_COMPONENT_UNITS,
}
RPE_FRAMES = {
    'rpe_translation_error': 'relative_translation_norm',
    'rpe_rotation_error': 'relative_rotation_angle',
    'rpe_translation_rate_error': 'relative_translation_norm',
    'rpe_rotation_rate_error': 'relative_rotation_angle',
    **{name: 'gt_body_end' for name in RPE_COMPONENT_UNITS},
}
RPE_DEFAULTS = dict(rpe_delta_sec=1.0, rpe_step_sec=0.1, rpe_max_gap_sec=1.0)


def validate_rpe_settings(config):
    for name in RPE_DEFAULTS:
        value = config[name]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not np.isfinite(value) or value <= 0):
            raise ValueError(f'{name} must be a finite positive number')


def compute_rpe(estimate, gt, config):
    """Compute E = (Q_start^-1 Q_end)^-1 (P_start^-1 P_end).

    Original trajectories are interpolated independently. Constant world-frame
    rigid alignment cancels in each relative transform and is unnecessary here.
    A pair is rejected if any part of its interval overlaps a long source gap.
    """
    validate_rpe_settings(config)
    delta = config['rpe_delta_sec']
    step = config['rpe_step_sec']
    max_gap = config['rpe_max_gap_sec']
    origin = float(gt.time[0])
    # Subtract the shared origin before interpolation to retain timestamp precision.
    estimate, gt = [Trajectory(t.time - origin, t.position, t.rotation, t.time_unit)
                    for t in (estimate, gt)]
    start = max(estimate.time[0], gt.time[0],
                config['time_min'] if config['time_min'] is not None else -np.inf)
    end = min(estimate.time[-1], gt.time[-1],
              config['time_max'] if config['time_max'] is not None else np.inf)
    tolerance = max(1e-10, abs(np.spacing(origin)) * 2)
    if min(delta, step) <= tolerance:
        raise ValueError('RPE delta and step must exceed the input timestamp precision')
    first = int(np.ceil((start - tolerance) / step))
    last = int(np.floor((end - delta + tolerance) / step))
    indices = np.arange(first, last + 1, dtype=np.int64)
    starts = np.clip(indices * step, start, end)
    ends = np.clip(indices * step + delta, start, end)
    candidate_count = len(indices)
    valid = np.ones(candidate_count, dtype=bool)
    for trajectory in (estimate, gt):
        gaps = np.diff(trajectory.time) > max_gap + tolerance
        left, right = trajectory.time[:-1][gaps], trajectory.time[1:][gaps]
        # Count open gap intervals intersecting each entire evaluation window.
        overlapping = (np.searchsorted(left, ends - tolerance, side='left')
                       - np.searchsorted(right, starts + tolerance, side='right'))
        valid &= overlapping == 0
    indices, starts, ends = indices[valid], starts[valid], ends[valid]
    if not len(indices):
        raise ValueError('No valid RPE pairs: check evaluation duration, rpe_delta_sec '
                         'and rpe_max_gap_sec against the input timestamps')
    relative = []
    for trajectory in (estimate, gt):
        a, b = interpolate(trajectory, starts), interpolate(trajectory, ends)
        relative.append((a.rotation.inv().apply(b.position - a.position),
                         a.rotation.inv() * b.rotation))
    (p_est, r_est), (p_gt, r_gt) = relative
    # E maps the estimated interval-end frame into the GT interval-end frame
    # after identifying their interval-start frames. Both vectors use E's axes.
    translation_vector = r_gt.inv().apply(p_est - p_gt)
    rotation_error = r_gt.inv() * r_est
    rotation_vector = np.degrees(rotation_error.as_rotvec())
    translation = np.linalg.norm(translation_vector, axis=1)
    rotation = np.degrees(rotation_error.magnitude())
    duration = ends - starts
    data = pd.DataFrame(dict(grid_index=indices, timestamp=origin + starts,
                             timestamp_end=origin + ends, delta_sec=duration,
                             rpe_translation_error=translation,
                             rpe_rotation_error=rotation,
                             rpe_translation_rate_error=translation / duration,
                             rpe_rotation_rate_error=rotation / duration))
    for name, values in [('translation', translation_vector), ('rotation_vector', rotation_vector),
                         ('translation_rate', translation_vector / duration[:, None]),
                         ('rotation_vector_rate', rotation_vector / duration[:, None])]:
        for i, axis in enumerate('xyz'):
            data[f'rpe_{name}_{axis}_error'] = values[:, i]
    metadata = dict(grid_origin_s=origin, delta_sec=delta, step_sec=step,
                    max_gap_sec=max_gap, candidate_pair_count=candidate_count,
                    valid_pair_count=len(data), excluded_gap_pair_count=int((~valid).sum()),
                    start_s=float(data.timestamp.iloc[0]),
                    end_s=float(data.timestamp_end.iloc[-1]),
                    statistics_weighting='uniform_time_grid',
                    interpolation='linear_position_slerp_rotation',
                    gap_policy='reject_window_overlapping_source_gap',
                    timestamp_reference='interval_start', component_frame='gt_body_end',
                    rotation_representation='rotation_vector_degrees')
    return data, metadata
