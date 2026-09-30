import time

import rospy
from sensor_msgs.msg import PointCloud2

try:
    from rosgraph_msgs.msg import Clock
except ImportError:
    Clock = None


class BagEndDetector:
    """Heuristic for a quiet playback; an experiment runner should also check rosbag's exit code."""
    def __init__(self, config, odom_logger):
        self.config = config
        self.odom_logger = odom_logger
        self.raw_cloud_first = None
        self.cloud_first = None
        self.cloud_last = None
        self.clock_last = None
        self._clock_seen = False
        if config.get('raw_cloud_topic'):
            self.raw_cloud_subscriber = rospy.Subscriber(
                config['raw_cloud_topic'], PointCloud2, self.on_raw_cloud, queue_size=1)
        rospy.Subscriber(config['cloud_topic'], PointCloud2, self.on_cloud, queue_size=1)
        if Clock is not None:
            rospy.Subscriber('/clock', Clock, self.on_clock, queue_size=1)
        self.timer = rospy.Timer(rospy.Duration(config.get('check_period_s', 0.5)), self.check)

    def on_raw_cloud(self, _message):
        if self.raw_cloud_first is None:
            self.raw_cloud_first = time.time()

    def on_cloud(self, _message):
        self.cloud_last = time.time()
        if self.cloud_first is None:
            self.cloud_first = self.cloud_last

    def on_clock(self, _message):
        self._clock_seen = True
        self.clock_last = time.time()

    def check(self, _event):
        now = time.time()
        if self.cloud_first is None and self.odom_logger.snapshot()['first_wall'] is None:
            return
        clock_quiet = self._clock_seen and now - self.clock_last > self.config.get('clock_quiet_time_s', 2.0)
        cloud_quiet = self.cloud_last is not None and now - self.cloud_last > self.config.get('cloud_quiet_time_s', 2.0)
        if not (clock_quiet or cloud_quiet):
            return
        odom_last = self.odom_logger.snapshot()['last_wall']
        if odom_last is not None and now - odom_last > self.config.get('odom_quiet_time_s', 2.0):
            rospy.signal_shutdown('bag and odometry became quiet')
        elif odom_last is None and cloud_quiet:
            rospy.signal_shutdown('bag became quiet before any odometry')
