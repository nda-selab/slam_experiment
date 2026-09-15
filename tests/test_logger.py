import csv
import sys
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from slam_logger.ground_truth import GroundTruth
from slam_logger.rate_calculator import calculate_rates


class EvaluationTests(unittest.TestCase):
    def test_rate_columns_and_ground_truth_interpolation(self):
        with tempfile.TemporaryDirectory() as directory:
            gt_path = Path(directory) / 'gt.csv'
            pd.DataFrame({'timestamp': [0, 2e9, 4e9], 'p_w_b_x': [0, 4, 8],
                          'p_w_b_y': [0, 0, 0], 'p_w_b_z': [0, 0, 0],
                          'roll_deg': [0, 0, 0], 'pitch_deg': [0, 0, 0],
                          'yaw_deg': [179, -179, -177]}).to_csv(gt_path, index=False)
            odom = pd.DataFrame({'timestamp': [0, 1, 2], 'p_w_b_x': [0, 1, 2],
                                 'p_w_b_y': [0, 0, 0], 'p_w_b_z': [0, 0, 0],
                                 'q_w_b_x': [0, 0, 0], 'q_w_b_y': [0, 0, 0],
                                 'q_w_b_z': [0, 0, 0], 'q_w_b_w': [1, 1, 1]})
            rates, _, interpolated = calculate_rates(odom, GroundTruth(gt_path))
            self.assertEqual(list(rates.columns), [
                'timestamp', 't_rel_s',
                'vx_est', 'vy_est', 'vz_est', 'vx_gt', 'vy_gt', 'vz_gt', 'vx_err', 'vy_err', 'vz_err',
                'roll_rate_est_deg_s', 'pitch_rate_est_deg_s', 'yaw_rate_est_deg_s',
                'roll_rate_gt_deg_s', 'pitch_rate_gt_deg_s', 'yaw_rate_gt_deg_s',
                'roll_rate_err_deg_s', 'pitch_rate_err_deg_s', 'yaw_rate_err_deg_s'])
            np.testing.assert_allclose(rates['vx_est'][1:], [1, 1])
            np.testing.assert_allclose(rates['vx_gt'][1:], [2, 2])
            np.testing.assert_allclose(rates['vx_err'][1:], [-1, -1])
            np.testing.assert_allclose(interpolated['yaw'], [179, 180, 181])
            self.assertTrue(np.isnan(rates['vx_est'][0]))
            no_gt, _, _ = calculate_rates(odom)
            self.assertTrue(no_gt['vx_gt'].isna().all())

    def test_odom_csv_fields_and_unique_trial_paths(self):
        rospy = types.ModuleType('rospy')
        rospy.Subscriber = lambda *args, **kwargs: None
        rospy.on_shutdown = lambda callback: None
        rospy.loginfo = lambda *args: None
        nav_msgs = types.ModuleType('nav_msgs')
        nav_msgs.msg = types.ModuleType('nav_msgs.msg')
        nav_msgs.msg.Odometry = type('Odometry', (), {})
        with unittest.mock.patch.dict(sys.modules, {'rospy': rospy, 'nav_msgs': nav_msgs,
                                                 'nav_msgs.msg': nav_msgs.msg}):
            from slam_logger.odom_logger import ODOM_COLUMNS, OdometryLogger
            with tempfile.TemporaryDirectory() as directory:
                one = OdometryLogger('/Odometry', directory)
                pose = types.SimpleNamespace(position=types.SimpleNamespace(x=1, y=2, z=3),
                                             orientation=types.SimpleNamespace(x=0, y=0, z=0, w=1))
                message = types.SimpleNamespace(header=types.SimpleNamespace(
                    stamp=types.SimpleNamespace(to_sec=lambda: 1.5)), pose=types.SimpleNamespace(pose=pose))
                one.callback(message)
                one.close()
                one.close()
                two = OdometryLogger('/Odometry', directory)
                self.assertEqual((one.path.name, two.path.name), ('odom_001.csv', 'odom_002.csv'))
                two.close()
                with one.path.open(newline='', encoding='utf-8') as stream:
                    reader = csv.DictReader(stream)
                    self.assertEqual(tuple(reader.fieldnames), ODOM_COLUMNS)
                    self.assertEqual(next(reader)['timestamp'], '1.5')


if __name__ == '__main__':
    unittest.main()
