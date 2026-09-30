import contextlib
import io
import os
from pathlib import Path
import runpy
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import yaml

from slam_experiment.settings import compose_config
from slam_experiment.runner import ExperimentRunner
from slam_logger.settings import load_config as load_logger_config

ROOT = Path(__file__).resolve().parents[1]


class BundledLoggerTests(unittest.TestCase):
    def test_all_conditions_resolve_from_another_working_directory(self):
        original_cwd = Path.cwd()
        with tempfile.TemporaryDirectory(prefix='logger integration ') as directory:
            try:
                os.chdir(directory)
                for bag, slam in (('longcorridor', 'fastlio2'), ('longcorridor', 'nvliom'),
                                  ('multifloor', 'fastlio2'), ('multifloor', 'nvliom'),
                                  ('multifloor', 'voxelmap')):
                    with self.subTest(bag=bag, slam=slam):
                        config = compose_config('velodyne', slam, bag)
                        config['ros']['setup_scripts'] = []
                        config['experiment']['result_root'] = directory
                        runner = ExperimentRunner(config, repeat_override=2, dry_run=True)
                        with contextlib.redirect_stdout(io.StringIO()):
                            self.assertEqual(runner.run(), 0)
                        outputs = []
                        for attempt in (1, 2):
                            trial = runner.session_dir / f'attempt_{attempt:03d}'
                            metadata = yaml.safe_load((trial / 'metadata.yaml').read_text())
                            command = metadata['commands']['logger']
                            self.assertEqual(Path(command[1]), ROOT / 'slam_logger/cli.py')
                            logger_config = Path(command[command.index('--config') + 1])
                            self.assertEqual(logger_config.parent, ROOT / 'slam_logger/config')
                            self.assertTrue(load_logger_config(logger_config)['odometry']['topic'])
                            output = Path(command[command.index('--output-dir') + 1])
                            self.assertEqual(output, trial / 'data')
                            self.assertNotIn('collect_from', config['logger'])
                            outputs.append(output)
                        self.assertNotEqual(*outputs)
            finally:
                os.chdir(original_cwd)

    def test_logger_entrypoint_writes_to_overridden_trial_directory(self):
        callbacks = []
        shutdown = []
        rospy = types.ModuleType('rospy')
        rospy.init_node = lambda *args: None
        rospy.loginfo = lambda *args: None
        rospy.on_shutdown = shutdown.append
        rospy.Subscriber = lambda topic, message_type, callback, **kwargs: (
            callbacks.append(callback) if topic == '/Odometry' else None)
        rospy.Duration = lambda value: value
        rospy.Timer = lambda *args: None
        pose = types.SimpleNamespace(position=types.SimpleNamespace(x=1, y=2, z=3),
                                     orientation=types.SimpleNamespace(x=0, y=0, z=0, w=1))
        message = types.SimpleNamespace(header=types.SimpleNamespace(
            stamp=types.SimpleNamespace(to_sec=lambda: 2.5)), pose=types.SimpleNamespace(pose=pose))

        def spin():
            for callback in callbacks:
                callback(message)
                jumped_pose = types.SimpleNamespace(
                    position=types.SimpleNamespace(x=100, y=2, z=3),
                    orientation=pose.orientation)
                callback(types.SimpleNamespace(header=types.SimpleNamespace(
                    stamp=types.SimpleNamespace(to_sec=lambda: 2.6)),
                    pose=types.SimpleNamespace(pose=jumped_pose)))
            for callback in shutdown:
                callback()

        rospy.spin = spin
        nav = types.ModuleType('nav_msgs')
        nav.msg = types.ModuleType('nav_msgs.msg')
        nav.msg.Odometry = object
        sensor = types.ModuleType('sensor_msgs.msg')
        sensor.PointCloud2 = object
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'attempt_001/data'
            with patch.dict(sys.modules, {'rospy': rospy, 'nav_msgs': nav, 'nav_msgs.msg': nav.msg,
                                         'sensor_msgs.msg': sensor}):
                # Ensure the module binds to this test's ROS stub.
                sys.modules.pop('slam_logger.odom_logger', None)
                sys.modules.pop('slam_logger.bag_end_detector', None)
                with patch.object(sys, 'argv', ['cli.py', '--config',
                                  str(ROOT / 'slam_logger/config/fastlio2.yaml'),
                                  '--output-dir', str(output)]), \
                        patch.dict(os.environ, {'SLAM_EXPERIMENT_TRIAL_DIR': str(output.parent)}):
                    runpy.run_path(str(ROOT / 'slam_logger/cli.py'), run_name='__main__')
                sys.modules.pop('slam_logger.odom_logger', None)
            csv_path = output / 'odom_001.csv'
            self.assertTrue(csv_path.is_file())
            self.assertIn('2.5,1,2,3,0,0,0,1', csv_path.read_text())
            failure = yaml.safe_load((output.parent / 'odometry_failure.yaml').read_text())
            self.assertEqual(failure['reason'], 'odometry_linear_speed')
            self.assertEqual(failure['timestamp'], 2.6)


if __name__ == '__main__':
    unittest.main()
