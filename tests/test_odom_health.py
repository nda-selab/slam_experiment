import contextlib
import csv
import io
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from slam_experiment.runner import ExperimentRunner
from slam_logger.odom_health import OdometryHealthMonitor, validate_health_config
from slam_logger.settings import load_config


def sample(stamp, x=0.0, yaw=0.0, sign=1):
    half_angle = math.radians(yaw) / 2
    return (stamp, x, 0.0, 0.0, 0.0, 0.0,
            sign * math.sin(half_angle), sign * math.cos(half_angle))


class OdometryHealthTests(unittest.TestCase):
    def test_normal_motion_quaternion_sign_and_angle_wrap(self):
        with tempfile.TemporaryDirectory() as directory:
            monitor = OdometryHealthMonitor({'enabled': True}, Path(directory) / 'failure.yaml')
            for row in (sample(1, yaw=179), sample(1.1, x=0.1, yaw=-179),
                        sample(1.2, x=0.2, yaw=-179, sign=-1)):
                monitor.observe(row)
            self.assertIsNone(monitor.failure)
            self.assertFalse(monitor.failure_path.exists())

    def test_single_jump_records_values_and_latches_first_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            monitor = OdometryHealthMonitor({'enabled': True}, Path(directory) / 'failure.yaml')
            monitor.observe(sample(10))
            monitor.observe(sample(10.1, x=2))
            failure = yaml.safe_load(monitor.failure_path.read_text())
            self.assertEqual(failure['reason'], 'odometry_linear_speed')
            self.assertAlmostEqual(failure['measured_value'], 20)
            self.assertEqual(failure['threshold'], 5)
            self.assertEqual(failure['timestamp'], 10.1)
            self.assertEqual(failure['position'], [2, 0, 0])
            self.assertEqual(failure['config']['consecutive_violations'], 1)
            monitor.observe(sample(11, x=100))
            self.assertEqual(yaml.safe_load(monitor.failure_path.read_text()), failure)
            self.assertFalse(monitor.failure_path.with_suffix('.tmp').exists())

    def test_consecutive_counts_reset_and_are_independent_per_metric(self):
        with tempfile.TemporaryDirectory() as directory:
            monitor = OdometryHealthMonitor({'enabled': True, 'consecutive_violations': 2},
                                            Path(directory) / 'failure.yaml')
            for row in (sample(0), sample(0.1, x=1), sample(0.2, x=1, yaw=60),
                        sample(0.3, x=1, yaw=60), sample(0.4, x=1, yaw=120)):
                monitor.observe(row)
            self.assertIsNone(monitor.failure)
            monitor.observe(sample(0.5, x=1, yaw=180))
            self.assertEqual(monitor.failure['reason'], 'odometry_angular_speed')
            self.assertEqual(monitor.failure['consecutive_violations'], 2)
            self.assertAlmostEqual(monitor.failure['angular_speed_deg_s'], 600)

    def test_duplicate_and_backward_timestamps_do_not_create_false_speed(self):
        with tempfile.TemporaryDirectory() as directory:
            monitor = OdometryHealthMonitor({'enabled': True}, Path(directory) / 'failure.yaml')
            for row in (sample(10), sample(10, x=100), sample(10.1, x=0.1),
                        sample(1, x=100), sample(1.1, x=100.1)):
                monitor.observe(row)
            self.assertIsNone(monitor.failure)

    def test_invalid_samples_fail_immediately_even_with_consecutive_filter(self):
        for row, reason in ((sample(float('nan')), 'nonfinite_pose_or_timestamp'),
                            (sample(1, x=float('inf')), 'nonfinite_pose_or_timestamp'),
                            ((1, 0, 0, 0, 0, float('nan'), 0, 1), 'nonfinite_pose_or_timestamp'),
                            ((1, 0, 0, 0, 0, 0, 0, 0), 'invalid_quaternion')):
            with self.subTest(reason=reason, row=row), tempfile.TemporaryDirectory() as directory:
                monitor = OdometryHealthMonitor({'enabled': True, 'consecutive_violations': 3},
                                                Path(directory) / 'failure.yaml')
                monitor.observe(row)
                self.assertEqual(monitor.failure['reason'], 'odometry_' + reason)

    def test_disabled_monitor_and_configuration_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            monitor = OdometryHealthMonitor({}, Path(directory) / 'failure.yaml')
            monitor.observe(sample(0))
            monitor.observe(sample(0.1, x=1000))
            self.assertIsNone(monitor.failure)
        for config in (None, {'enabled': 'false'}, {'max_linear_speed_m_s': 0},
                       {'max_linear_speed_m_s': float('nan')},
                       {'max_angular_speed_deg_s': float('inf')},
                       {'consecutive_violations': 1.5}, {'consecutive_violations': True},
                       {'consecutive_violations': 0}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                validate_health_config(config)
        root = Path(__file__).resolve().parents[1]
        for slam in ('fastlio2', 'nvliom', 'voxelmap'):
            self.assertTrue(load_config(root / 'slam_logger/config' / (slam + '.yaml'))
                            ['odometry_health']['enabled'])


class RunnerHealthTests(unittest.TestCase):
    def test_failure_during_playback_drain_or_shutdown_retries_same_condition(self):
        for phase in ('playback', 'drain', 'shutdown'):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as directory:
                processes = []

                class FakeProcess:
                    def __init__(self, name, command, log_path, env):
                        self.name = name
                        self.trial = Path(env['SLAM_EXPERIMENT_TRIAL_DIR'])
                        self.returncode = 0
                        self.stopped = False
                        processes.append(self)

                    def report_failure(self):
                        if self.trial.name == 'attempt_001':
                            monitor = OdometryHealthMonitor({'enabled': True},
                                                            self.trial / 'odometry_failure.yaml')
                            monitor.observe(sample(1))
                            monitor.observe(sample(1.1, x=10))

                    def start(self):
                        if self.name == 'bag' and phase == 'playback':
                            self.report_failure()

                    def is_running(self):
                        if self.name == 'bag':
                            if phase == 'drain':
                                self.report_failure()
                            return False
                        return not self.stopped

                    def stop(self):
                        if self.name == 'logger' and phase == 'shutdown':
                            self.report_failure()
                        self.stopped = True

                config = {
                    'experiment': {'result_root': directory, 'name': 'aug_num_aug_points_3',
                                   'required_successes': 1, 'max_failures': 1},
                    'startup': {'slam_delay_s': 0, 'logger_delay_s': 0, 'preprocess_delay_s': 0},
                    'shutdown': {'post_bag_delay_s': 0.01},
                    'slam': {'command': ['slam']}, 'logger': {'command': ['logger']},
                    'bag': {'command': ['bag']}, '_config_path': None,
                    'preprocess': {'command': ['augment'], 'node_name': 'augment',
                                   'params': {'num_aug_points': 3}},
                }
                runner = ExperimentRunner(config)
                with patch('slam_experiment.runner.ManagedProcess', FakeProcess), \
                        patch.object(runner, '_ensure_ros_master', return_value=None), \
                        patch.object(runner, '_set_use_sim_time'), \
                        patch.object(runner, '_run_parameter_commands'), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(runner.run(), 0)
                with runner.summary_path.open() as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual([row['status'] for row in rows], ['failed', 'success'])
                self.assertEqual([row['target_success_index'] for row in rows], ['1', '1'])
                self.assertEqual([row['num_aug_points'] for row in rows], ['3', '3'])
                self.assertEqual(rows[0]['reason'], 'odometry_linear_speed')
                metadata = yaml.safe_load((runner.session_dir / 'attempt_001/metadata.yaml').read_text())
                self.assertEqual(metadata['odometry_failure']['timestamp'], 1.1)
                self.assertAlmostEqual(metadata['odometry_failure']['measured_value'], 100)
                self.assertTrue(all(process.stopped for process in processes))


if __name__ == '__main__':
    unittest.main()
