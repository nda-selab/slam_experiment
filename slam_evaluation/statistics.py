"""Sample-weighted statistics of errors; population standard deviation."""
import numpy as np
import pandas as pd

from .rpe import RPE_FRAMES, RPE_UNITS


def error_statistics(values):
    if not len(values) or not np.isfinite(values).all():
        raise ValueError('Statistics require non-empty finite errors')
    return dict(count=len(values), mean=np.mean(values), std=np.std(values),
                median=np.median(values), mae=np.mean(np.abs(values)),
                rmse=np.sqrt(np.mean(values ** 2)), max_abs=np.max(np.abs(values)))


def summarize_rpe(data):
    return pd.DataFrame([dict(metric=name, unit=unit,
                              frame=RPE_FRAMES[name],
                              **error_statistics(data[name].to_numpy()))
                         for name, unit in RPE_UNITS.items() if name in data])


def summarize(pose, motion, config, rpe=None):
    rows = []
    for data in (pose, motion):
        for column in data:
            if not (column.endswith('_error') or column.endswith('_error_norm')):
                continue
            values = data[column].to_numpy()
            if not np.isfinite(values).all():
                raise ValueError(f'Non-finite metric: {column}')
            if column.startswith('position'):
                unit, frame = 'm', config['position_error_frame']
            elif column.startswith('attitude'):
                unit, frame = 'deg', 'rotation_angle'
            elif column.startswith('angular'):
                unit, frame = 'deg/s', config['angular_velocity_error_frame']
            else:
                unit, frame = 'm/s', config['linear_velocity_error_frame']
            rows.append(dict(metric=column, unit=unit, frame=frame, **error_statistics(values)))
    result = pd.DataFrame(rows)
    return pd.concat([result, summarize_rpe(rpe)], ignore_index=True) if rpe is not None else result
