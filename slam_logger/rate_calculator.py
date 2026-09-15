import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation


def _difference(values):
    values = np.asarray(values, dtype=float)
    differences = np.full(values.shape, np.nan)
    valid = np.isfinite(values[1:]) & np.isfinite(values[:-1])
    differences[1:][valid] = np.diff(values)[valid]
    return differences


def _derivative(values, dt):
    differences = _difference(values)
    result = np.full(differences.shape, np.nan)
    valid = np.isfinite(differences) & np.isfinite(dt) & (dt > 1e-9)
    result[valid] = differences[valid] / dt[valid]
    return result


def calculate_rates(odom, ground_truth=None):
    """World-frame position differences and Euler angle rates (not body angular velocity)."""
    required = ('timestamp', 'p_w_b_x', 'p_w_b_y', 'p_w_b_z',
                'q_w_b_x', 'q_w_b_y', 'q_w_b_z', 'q_w_b_w')
    missing = set(required) - set(odom.columns)
    if missing:
        raise ValueError('Missing odometry columns: {}'.format(sorted(missing)))
    stamps = odom['timestamp'].to_numpy(dtype=float)
    dt = _difference(stamps)
    n = len(stamps)
    angles = np.full((n, 3), np.nan)
    if n:
        quaternions = odom[list(required[4:])].to_numpy(dtype=float)
        valid = np.isfinite(quaternions).all(axis=1) & (np.linalg.norm(quaternions, axis=1) > 0)
        if valid.any():
            angles[valid] = Rotation.from_quat(quaternions[valid]).as_euler('xyz', degrees=False)
    # Original logger unwraps each Euler component before finite differences.
    for index in range(3):
        if np.isfinite(angles[:, index]).all():
            angles[:, index] = np.degrees(np.unwrap(angles[:, index]))
        else:
            angles[:, index] = np.degrees(angles[:, index])
    est = {key: _derivative(odom['p_w_b_' + key].to_numpy(dtype=float), dt)
           for key in ('x', 'y', 'z')}
    for index, key in enumerate(('roll', 'pitch', 'yaw')):
        est[key] = _derivative(angles[:, index], dt)
    gt_pose = ground_truth.interpolate_pose(stamps) if ground_truth else None
    gt = {key: _derivative(gt_pose[key], dt) if gt_pose else np.full(n, np.nan)
          for key in ('x', 'y', 'z', 'roll', 'pitch', 'yaw')}

    t0 = ground_truth.stamp[0] if ground_truth and ground_truth.stamp.size else stamps[0] if n else 0.0
    result = {'timestamp': stamps, 't_rel_s': stamps - t0}
    for kind in ('est', 'gt', 'err'):
        for key in ('x', 'y', 'z'):
            result['v' + key + '_' + kind] = (est[key] if kind == 'est' else gt[key] if kind == 'gt'
                                              else est[key] - gt[key])
    for kind in ('est', 'gt', 'err'):
        for key in ('roll', 'pitch', 'yaw'):
            result[key + '_rate_' + kind + '_deg_s'] = (est[key] if kind == 'est' else gt[key] if kind == 'gt'
                                                       else est[key] - gt[key])
    return pd.DataFrame(result), angles, gt_pose
