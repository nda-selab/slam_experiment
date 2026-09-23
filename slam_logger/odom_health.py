"""Odometry health checks independent of ROS; publish the first failure atomically."""
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import yaml


def validate_health_config(config):
    if not isinstance(config, dict):
        raise ValueError('odometry_health must be a YAML mapping')
    result = dict(enabled=False, max_linear_speed_m_s=5.0,
                  max_angular_speed_deg_s=180.0, consecutive_violations=1)
    result.update(config)
    if not isinstance(result['enabled'], bool):
        raise ValueError('odometry_health.enabled must be a boolean')
    for key in ('max_linear_speed_m_s', 'max_angular_speed_deg_s'):
        value = result[key]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value <= 0):
            raise ValueError('odometry_health.{} must be finite and positive'.format(key))
    count = result['consecutive_violations']
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError('odometry_health.consecutive_violations must be a positive integer')
    return result


class OdometryHealthMonitor:
    def __init__(self, config, failure_path):
        self.config = validate_health_config(config)
        self.failure_path = Path(failure_path)
        self.previous = None
        self.counts = {'linear_speed': 0, 'angular_speed': 0}
        self.failure = None

    def observe(self, row):
        """Consume (stamp, x, y, z, qx, qy, qz, qw) under the logger's lock."""
        if not self.config['enabled'] or self.failure is not None:
            return
        stamp, *pose = row
        if not all(math.isfinite(value) for value in row):
            self._fail('nonfinite_pose_or_timestamp', row)
            return
        norm = math.hypot(*pose[3:])
        if norm < 1e-12 or not math.isfinite(norm):
            self._fail('invalid_quaternion', row)
            return
        quaternion = tuple(value / norm for value in pose[3:])
        current = (stamp, tuple(pose[:3]), quaternion)
        previous = self.previous
        if previous is None or stamp < previous[0]:
            self.previous = current
            self.counts = dict.fromkeys(self.counts, 0)
            return
        if stamp == previous[0]:
            return
        self.previous = current
        dt = stamp - previous[0]
        distance = math.dist(current[1], previous[1])
        # q and -q represent the same orientation; use the shortest rotation.
        dot = abs(sum(a * b for a, b in zip(quaternion, previous[2])))
        angle = math.degrees(2.0 * math.acos(min(1.0, dot)))
        values = {'linear_speed': distance / dt, 'angular_speed': angle / dt}
        limits = {'linear_speed': self.config['max_linear_speed_m_s'],
                  'angular_speed': self.config['max_angular_speed_deg_s']}
        for metric, value in values.items():
            self.counts[metric] = self.counts[metric] + 1 if value > limits[metric] else 0
        for metric, value in values.items():
            if self.counts[metric] >= self.config['consecutive_violations']:
                self._fail(metric, row, measured_value=value, threshold=limits[metric],
                           consecutive_violations=self.counts[metric], dt_s=dt,
                           displacement_m=distance, rotation_deg=angle,
                           linear_speed_m_s=values['linear_speed'],
                           angular_speed_deg_s=values['angular_speed'],
                           previous_timestamp=previous[0])
                return

    def _fail(self, reason, row, **details):
        failure = dict(reason='odometry_' + reason, timestamp=row[0],
                       detected_at=datetime.now(timezone.utc).isoformat(),
                       position=list(row[1:4]), quaternion=list(row[4:8]),
                       config=self.config, **details)
        self.failure_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.failure_path.with_suffix('.tmp')
        with temporary.open('w', encoding='utf-8') as stream:
            yaml.safe_dump(failure, stream, sort_keys=False)
        os.replace(temporary, self.failure_path)
        self.failure = failure
