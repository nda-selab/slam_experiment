import csv
import os
import threading
from pathlib import Path

import rospy
from nav_msgs.msg import Odometry

from .odom_health import OdometryHealthMonitor


ODOM_COLUMNS = ('timestamp', 'p_w_b_x', 'p_w_b_y', 'p_w_b_z',
                'q_w_b_x', 'q_w_b_y', 'q_w_b_z', 'q_w_b_w')


def reserve_odom_path(output_dir):
    """Reserve a unique output file without replacing an earlier trial."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for index in range(1, 1000000):
        if list(output_dir.glob('*_{:03d}.*'.format(index))):
            continue
        path = output_dir / 'odom_{:03d}.csv'.format(index)
        try:
            return path, path.open('x', newline='', encoding='utf-8')
        except FileExistsError:
            continue
    raise RuntimeError('No available odom CSV filename in {}'.format(output_dir))


class OdometryLogger:
    def __init__(self, topic, output_dir, flush_every=1, health_config=None):
        self.path, self._stream = reserve_odom_path(output_dir)
        self._writer = csv.writer(self._stream)
        self._writer.writerow(ODOM_COLUMNS)
        self._stream.flush()
        self._lock = threading.Lock()
        self._closed = False
        self.count = 0
        self.first_wall = None
        self.last_wall = None
        self.first_stamp = None
        self.last_stamp = None
        self.hz_sum = 0.0
        self.hz_count = 0
        self.flush_every = max(1, int(flush_every))
        self.health = None
        if health_config and health_config.get('enabled', False):
            trial_dir = os.environ.get('SLAM_EXPERIMENT_TRIAL_DIR')
            failure_path = (Path(trial_dir) / 'odometry_failure.yaml' if trial_dir else
                            self.path.with_name('odometry_failure_' + self.path.stem.split('_')[-1] + '.yaml'))
            self.health = OdometryHealthMonitor(health_config, failure_path)
        self.subscriber = rospy.Subscriber(topic, Odometry, self.callback, queue_size=100)
        rospy.on_shutdown(self.close)

    def callback(self, msg):
        import time
        stamp = msg.header.stamp.to_sec()
        position = msg.pose.pose.position
        quaternion = msg.pose.pose.orientation
        row = (stamp, position.x, position.y, position.z,
               quaternion.x, quaternion.y, quaternion.z, quaternion.w)
        with self._lock:
            if self._closed:
                return
            now = time.time()
            if self.first_wall is None:
                self.first_wall = now
                self.first_stamp = stamp
            if self.last_stamp is not None:
                dt = stamp - self.last_stamp
                if dt > 1e-6:
                    self.hz_sum += 1.0 / dt
                    self.hz_count += 1
            self._writer.writerow(row)
            self.count += 1
            self.last_stamp = stamp
            self.last_wall = now
            if self.count % self.flush_every == 0:
                self._stream.flush()
            if self.health is not None:
                self.health.observe(row)
                if self.health.failure is not None:
                    self._stream.flush()

    def snapshot(self):
        with self._lock:
            return dict(count=self.count, first_wall=self.first_wall, last_wall=self.last_wall,
                        mean_hz=self.hz_sum / self.hz_count if self.hz_count else 0.0)

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._stream.flush()
            self._stream.close()
            self._closed = True
        rospy.loginfo('Saved %d odometry samples: %s', self.count, self.path)
