import csv
from pathlib import Path
import runpy
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import yaml


ROOT = Path(__file__).resolve().parents[1]


class RuntimeSummaryTests(unittest.TestCase):
    def run_logger(self, events, raw_topic=True):
        callbacks = {}
        shutdown = []
        wall = [90.0]
        rospy = types.ModuleType('rospy')
        rospy.init_node = lambda *args: None
        rospy.loginfo = lambda *args: None
        rospy.on_shutdown = shutdown.append
        rospy.Subscriber = lambda topic, message_type, callback, **kwargs: callbacks.update({topic: callback})
        rospy.Duration = lambda value: value
        rospy.Timer = lambda *args: None
        pose = types.SimpleNamespace(position=types.SimpleNamespace(x=1, y=2, z=3),
                                     orientation=types.SimpleNamespace(x=0, y=0, z=0, w=1))
        message = types.SimpleNamespace(header=types.SimpleNamespace(
            stamp=types.SimpleNamespace(to_sec=lambda: 1000.0)), pose=types.SimpleNamespace(pose=pose))

        def spin():
            for topic, timestamp in events:
                wall[0] = timestamp
                callbacks[topic](message)
            wall[0] = 200.0  # Shutdown waiting must not enter cloud-to-odom measurements.
            for callback in shutdown:
                callback()

        rospy.spin = spin
        nav = types.ModuleType('nav_msgs.msg')
        nav.Odometry = object
        sensor = types.ModuleType('sensor_msgs.msg')
        sensor.PointCloud2 = object
        clock = types.ModuleType('rosgraph_msgs.msg')
        clock.Clock = object
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'data'
            config = {'odometry': {'topic': '/Odometry', 'output_dir': str(output)},
                      'bag_end_detector': {'enabled': True, 'cloud_topic': '/augmented_cloud'}}
            if raw_topic:
                config['bag_end_detector']['raw_cloud_topic'] = '/velodyne_points'
            config_path = Path(directory) / 'config.yaml'
            config_path.write_text(yaml.safe_dump(config), encoding='utf-8')
            with patch.dict(sys.modules, {'rospy': rospy, 'nav_msgs.msg': nav,
                                         'sensor_msgs.msg': sensor, 'rosgraph_msgs.msg': clock}), \
                    patch('time.time', side_effect=lambda: wall[0]), \
                    patch.object(sys, 'argv', ['cli.py', '--config', str(config_path)]):
                for name in ('slam_logger.odom_logger', 'slam_logger.bag_end_detector'):
                    sys.modules.pop(name, None)
                runpy.run_path(str(ROOT / 'slam_logger/cli.py'), run_name='__main__')
            with (output / 'summary_runtime_001.csv').open(newline='', encoding='utf-8') as stream:
                return next(csv.DictReader(stream))

    def test_first_raw_cloud_to_last_odom_uses_wall_time(self):
        row = self.run_logger([
            ('/velodyne_points', 100.0), ('/augmented_cloud', 103.0),
            ('/Odometry', 105.0), ('/velodyne_points', 106.0),
            ('/augmented_cloud', 108.0), ('/Odometry', 110.0)])
        self.assertEqual(float(row['raw_cloud_first_wall_s']), 100.0)
        self.assertEqual(float(row['raw_cloud_to_last_odom_s']), 10.0)
        self.assertEqual(float(row['cloud_to_last_odom_s']), 7.0)
        self.assertEqual(float(row['wall_elapsed_s']), 110.0)
        self.assertEqual(row['odom_samples'], '2')

    def test_raw_elapsed_does_not_require_augmented_cloud(self):
        row = self.run_logger([('/velodyne_points', 100.0), ('/Odometry', 110.0)])
        self.assertEqual(float(row['raw_cloud_to_last_odom_s']), 10.0)
        self.assertEqual(float(row['cloud_to_last_odom_s']), 0.0)

    def test_missing_receipts_leave_new_measurements_blank(self):
        for events, expected_first in [([], ''), ([('/Odometry', 110.0)], ''),
                                       ([('/velodyne_points', 100.0)], '100.0')]:
            with self.subTest(events=events):
                row = self.run_logger(events)
                self.assertEqual(row['raw_cloud_first_wall_s'], expected_first)
                self.assertEqual(row['raw_cloud_to_last_odom_s'], '')

    def test_config_without_raw_topic_keeps_existing_measurement(self):
        row = self.run_logger([('/augmented_cloud', 103.0), ('/Odometry', 110.0)], raw_topic=False)
        self.assertEqual(float(row['cloud_to_last_odom_s']), 7.0)
        self.assertEqual(row['raw_cloud_first_wall_s'], '')
        self.assertEqual(row['raw_cloud_to_last_odom_s'], '')


if __name__ == '__main__':
    unittest.main()
