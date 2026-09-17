"""Sample-weighted statistics of errors; population standard deviation."""
import numpy as np
import pandas as pd


def summarize(pose, motion, config):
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
            rows.append(dict(metric=column, unit=unit, frame=frame, count=len(values),
                             mean=np.mean(values), std=np.std(values), mae=np.mean(np.abs(values)),
                             rmse=np.sqrt(np.mean(values ** 2)), max_abs=np.max(np.abs(values))))
    return pd.DataFrame(rows)
