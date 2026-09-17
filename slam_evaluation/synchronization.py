"""Select evaluation samples and interpolate ground truth without extrapolation."""
import numpy as np
from scipy.spatial.transform import Slerp

from .io import Trajectory


def interpolate(trajectory, time):
    origin = trajectory.time[0]
    source = trajectory.time - origin
    query = time - origin
    position = np.column_stack([np.interp(query, source, trajectory.position[:, i]) for i in range(3)])
    rotation = Slerp(source, trajectory.rotation)(query)
    return Trajectory(time, position, rotation, trajectory.time_unit)


def synchronize(estimate, gt, time_min=None, time_max=None):
    for value in (time_min, time_max):
        if value is not None and not np.isfinite(value):
            raise ValueError('Evaluation bounds must be finite')
    if time_min is not None and time_max is not None and time_min >= time_max:
        raise ValueError('time_min must be smaller than time_max')
    start = max(estimate.time[0], gt.time[0], gt.time[0] + time_min if time_min is not None else -np.inf)
    end = min(estimate.time[-1], gt.time[-1], gt.time[0] + time_max if time_max is not None else np.inf)
    mask = (estimate.time >= start) & (estimate.time <= end)
    if mask.sum() < 2:
        raise ValueError('Evaluation interval must contain at least two estimated poses within GT coverage')
    selected = Trajectory(estimate.time[mask], estimate.position[mask], estimate.rotation[mask], estimate.time_unit)
    return selected, interpolate(gt, selected.time)
