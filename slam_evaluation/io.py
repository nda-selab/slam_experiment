"""Validated trajectory input. Internal time unit is seconds."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation


@dataclass
class Trajectory:
    time: np.ndarray
    position: np.ndarray
    rotation: Rotation
    time_unit: str = 's'


def load_trajectory(path, time_unit='s', allow_euler=False):
    data = pd.read_csv(Path(path))
    position_columns = ['p_w_b_' + axis for axis in 'xyz']
    quat_columns = ['q_w_b_' + axis for axis in 'xyzw']
    required = ['timestamp'] + position_columns
    use_quat = all(column in data for column in quat_columns)
    rotation_columns = quat_columns if use_quat else ['roll_deg', 'pitch_deg', 'yaw_deg']
    if not use_quat and not allow_euler:
        rotation_columns = quat_columns
    required += rotation_columns
    missing = set(required) - set(data.columns)
    if missing:
        raise ValueError(f'{path}: missing columns {sorted(missing)}')
    values = data[required].to_numpy(dtype=float)
    if len(values) < 2 or not np.isfinite(values).all():
        raise ValueError(f'{path}: at least two finite poses are required')
    timestamps = values[:, 0]
    if time_unit == 'auto':
        median = np.median(np.abs(timestamps))
        time_unit = 'ns' if median >= 1e17 else 'us' if median >= 1e14 else 'ms' if median >= 1e11 else 's'
    scales = {'s': 1, 'ms': 1e3, 'us': 1e6, 'ns': 1e9}
    if time_unit not in scales:
        raise ValueError('Time unit must be s, ms, us, ns or auto')
    timestamps = timestamps / scales[time_unit]
    if np.any(np.diff(timestamps) <= 0):
        raise ValueError(f'{path}: timestamps must be strictly increasing; fix duplicates/reversals explicitly')
    orientation = values[:, 4:]
    if use_quat:
        if np.any(np.linalg.norm(orientation, axis=1) < 1e-12):
            raise ValueError(f'{path}: zero quaternion')
        rotations = Rotation.from_quat(orientation)
    else:
        rotations = Rotation.from_euler('xyz', orientation, degrees=True)
    return Trajectory(timestamps, values[:, 1:4], rotations, time_unit)
