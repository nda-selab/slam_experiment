import csv
import threading

import rospy
from nav_msgs.msg import Odometry


PERFORMANCE_COLUMNS = ('t_odom_rel_s', 'odom_dt_s', 'odom_hz', 'latency_s')


class OdometryPerformanceMonitor:
    def __init__(self, topic, output_path):
        self._stream = output_path.open('x', newline='', encoding='utf-8')
        self._writer = csv.writer(self._stream)
        self._writer.writerow(PERFORMANCE_COLUMNS)
        self._lock = threading.Lock()
        self.first_stamp = None
        self.previous_stamp = None
        rospy.Subscriber(topic, Odometry, self.callback, queue_size=100)
        rospy.on_shutdown(self.close)

    def callback(self, msg):
        stamp = msg.header.stamp.to_sec()
        with self._lock:
            if self._stream.closed:
                return
            if self.first_stamp is None:
                self.first_stamp = stamp
            dt = stamp - self.previous_stamp if self.previous_stamp is not None else 0.0
            hz = 1.0 / dt if dt > 1e-6 else 0.0
            self._writer.writerow((stamp - self.first_stamp, dt, hz, rospy.get_time() - stamp))
            self._stream.flush()
            self.previous_stamp = stamp

    def close(self):
        with self._lock:
            if not self._stream.closed:
                self._stream.close()
