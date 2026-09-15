import numpy as np
import pandas as pd


class GroundTruth:
    def __init__(self, csv_path):
        data = pd.read_csv(csv_path)
        required = ('timestamp', 'p_w_b_x', 'p_w_b_y', 'p_w_b_z',
                    'roll_deg', 'pitch_deg', 'yaw_deg')
        missing = set(required) - set(data.columns)
        if missing:
            raise ValueError('Missing ground truth columns: {}'.format(sorted(missing)))
        self.stamp = data['timestamp'].to_numpy(dtype=float) / 1e9  # Original logger: GT in ns.
        if self.stamp.size and (not np.all(np.isfinite(self.stamp)) or np.any(np.diff(self.stamp) <= 0)):
            raise ValueError('Ground truth timestamps must be finite and strictly increasing')
        self.values = {
            'x': data['p_w_b_x'].to_numpy(dtype=float),
            'y': data['p_w_b_y'].to_numpy(dtype=float),
            'z': data['p_w_b_z'].to_numpy(dtype=float),
            'roll': data['roll_deg'].to_numpy(dtype=float),
            'pitch': data['pitch_deg'].to_numpy(dtype=float),
            'yaw': data['yaw_deg'].to_numpy(dtype=float)
        }
        for key in ('roll', 'pitch', 'yaw'):
            self.values[key] = np.degrees(np.unwrap(np.radians(self.values[key])))

    def interpolate_pose(self, stamps):
        stamps = np.asarray(stamps, dtype=float)
        if not self.stamp.size:
            return {key: np.full(stamps.shape, np.nan) for key in self.values}
        return {key: np.interp(stamps, self.stamp, values, left=np.nan, right=np.nan)
                for key, values in self.values.items()}
