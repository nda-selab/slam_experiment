import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import yaml

import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation

from slam_evaluation.alignment import align
from slam_evaluation.batch import evaluate_batch
from slam_evaluation.comparison import compare
from slam_evaluation.evaluator import DEFAULTS, evaluate, load_settings
from slam_evaluation.io import Trajectory, load_trajectory
from slam_evaluation.metrics import compute_errors
from slam_evaluation.plotter import aggregate_group_errors
from slam_evaluation.synchronization import synchronize
from slam_evaluation.viewer import write_comparison_viewer

ROOT = Path(__file__).resolve().parents[1]


def trajectory(time, position=None, rotation=None):
    time = np.asarray(time, dtype=float)
    if position is None:
        position = np.column_stack([time, np.zeros((len(time), 2))])
    if rotation is None:
        rotation = Rotation.from_euler('z', np.zeros(len(time)))
    return Trajectory(time, np.asarray(position, dtype=float), rotation)


def write_csv(path, data, scale=1):
    frame = pd.DataFrame({'timestamp': data.time * scale})
    for i, axis in enumerate('xyz'):
        frame['p_w_b_' + axis] = data.position[:, i]
    for i, axis in enumerate('xyzw'):
        frame['q_w_b_' + axis] = data.rotation.as_quat()[:, i]
    frame.to_csv(path, index=False)


class EvaluationTests(unittest.TestCase):
    def test_comparison_viewer_embeds_safe_bounded_data(self):
        with tempfile.TemporaryDirectory() as directory:
            grid = np.linspace(0, 10, 1000)
            aggregate = {'position_x_error': (grid, np.ones_like(grid))}
            name = '</script><script>alert(1)</script>'
            pd.DataFrame([dict(group=name, metric='position_x_error', unit='m',
                               frame='gt_body', trial_count=2, rmse_mean=1.25,
                               rmse_std=0.25, rmse_min=1, rmse_max=1.5,
                               mae_mean=0.75, mae_std=0.1, mae_min=0.65,
                               mae_max=0.85)]).to_csv(Path(directory) / 'group_statistics.csv', index=False)
            write_comparison_viewer({'pose': [(name, grid, aggregate)]}, Path(directory))
            html = (Path(directory) / 'comparison_viewer.html').read_text()
            self.assertNotIn(name, html)
            payload = html.split('<script id="plot-data" type="application/json">', 1)[1].split('</script>', 1)[0]
            parsed = json.loads(payload)
            self.assertEqual(parsed['groups'][0]['name'], name)
            self.assertEqual(parsed['statistics'][0]['rmse_mean'], 1.25)
            self.assertEqual(parsed['statistics'][0]['mae_std'], 0.1)
            self.assertEqual(parsed['metrics'][0]['unit'], 'm')
            self.assertEqual(len(parsed['groups'][0]['series']['pose']['time']), 600)
            self.assertEqual(parsed['groups'][0]['series']['pose']['time'][-1], 10)

    def test_batch_cli_relative_paths_groups_and_plots(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_dir = root / 'config'
            config_dir.mkdir()
            write_csv(root / 'gt.csv', trajectory([0, 1, 2]), 1e9)
            for index, offset in enumerate([1, 3]):
                write_csv(root / f'est{index}.csv', trajectory([0, 1, 2],
                          position=[[offset, 0, 0], [1 + offset, 0, 0], [2 + offset, 0, 0]]),
                          1000 if index == 1 else 1)
            (config_dir / 'settings.yaml').write_text('alignment: none\n')
            manifest = dict(evaluation_config='settings.yaml', gt_csv='../gt.csv',
                            estimate_time_unit='s', gt_time_unit='ns', time_min=0, time_max=2,
                            output_dir='../output', trials=[
                dict(label=f'trial{index}', group='method', csv=f'../est{index}.csv',
                     **({'estimate_time_unit': 'ms'} if index == 1 else {})) for index in range(2)])
            path = config_dir / 'batch.yaml'
            path.write_text(yaml.safe_dump(manifest))
            result = subprocess.run([sys.executable, str(ROOT / 'slam_evaluation/cli_batch.py'),
                                     '--config', str(path), '--plot'], cwd='/tmp',
                                    env={**os.environ, 'MPLCONFIGDIR': str(root / 'mpl')},
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = pd.read_csv(root / 'output/comparison/group_statistics.csv')
            row = summary[summary.metric == 'position_error_norm'].iloc[0]
            self.assertEqual((row.trial_count, row.rmse_mean, row.rmse_std), (2, 2, 1))
            self.assertEqual((row.mae_mean, row.mae_std, row.mae_min, row.mae_max),
                             (2, 1, 1, 3))
            self.assertTrue((root / 'output/comparison/comparison.svg').is_file())
            self.assertTrue((root / 'output/comparison/group_statistics.svg').is_file())
            self.assertTrue((root / 'output/comparison/trial_statistics_01_method.svg').is_file())
            self.assertTrue((root / 'output/comparison/group_timeseries_01_method_pose.svg').is_file())
            self.assertTrue((root / 'output/comparison/group_timeseries_01_method_motion.svg').is_file())
            self.assertTrue((root / 'output/comparison/comparison_timeseries_pose.svg').is_file())
            self.assertTrue((root / 'output/comparison/comparison_timeseries_motion.svg').is_file())
            viewer = root / 'output/comparison/comparison_viewer.html'
            self.assertTrue(viewer.is_file())
            payload = viewer.read_text().split('<script id="plot-data" type="application/json">', 1)[1].split('</script>', 1)[0]
            viewer_data = json.loads(payload)
            self.assertEqual([group['name'] for group in viewer_data['groups']], ['method'])
            self.assertEqual(len(viewer_data['metrics']), 13)
            position_stats = next(row for row in viewer_data['statistics']
                                  if row['metric'] == 'position_error_norm')
            self.assertEqual((position_stats['trial_count'], position_stats['rmse_mean'],
                              position_stats['rmse_std']), (2, 2, 1))
            self.assertEqual((position_stats['mae_mean'], position_stats['mae_std'],
                              position_stats['mae_min'], position_stats['mae_max']),
                             (2, 1, 1, 3))
            pose_svg = (root / 'output/comparison/comparison_timeseries_pose.svg').read_text()
            motion_svg = (root / 'output/comparison/comparison_timeseries_motion.svg').read_text()
            for axis in 'xyz':
                self.assertIn(f'position_{axis}_error', pose_svg)
                self.assertIn(f'velocity_{axis}_error', motion_svg)
                self.assertIn(f'angular_velocity_{axis}_error', motion_svg)
            self.assertTrue((root / 'output/trials/trial0/plots/statistics.svg').is_file())
            self.assertEqual(len(list((root / 'output/trials/trial0/plots').glob('*.svg'))), 8)
            saved = yaml.safe_load((root / 'output/batch_config.yaml').read_text())
            self.assertEqual(saved['gt_csv'], str(root / 'gt.csv'))
            self.assertEqual(saved['min_common_interval_fraction'], 0.98)
            self.assertEqual(saved['trials'][1]['estimate_time_unit'], 'ms')
            settings = yaml.safe_load((root / 'output/evaluation_settings.yaml').read_text())
            self.assertEqual(settings['gt_csv'], str(root / 'gt.csv'))
            self.assertEqual((settings['time_min'], settings['time_max']), (0, 2))
            trial_settings = yaml.safe_load((root / 'output/trials/trial1/evaluation_config.yaml').read_text())
            self.assertEqual(trial_settings['estimate_time_unit'], 'ms')
            with self.assertRaisesRegex(ValueError, 'already exists'):
                evaluate_batch(path)

    def test_batch_preflight_and_single_trial(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_csv(root / 'gt.csv', trajectory([0, 1, 2]), 1e9)
            write_csv(root / 'est.csv', trajectory([0, 1, 2]))
            (root / 'settings.yaml').write_text(
                'gt_csv: missing_common_gt.csv\nestimate_time_unit: ms\n'
                'gt_time_unit: s\ntime_min: 100\n')
            trial = dict(label='trial', group='method', csv='est.csv')
            manifest = dict(evaluation_config='settings.yaml', gt_csv='gt.csv',
                            estimate_time_unit='s', gt_time_unit='ns', time_min=None, time_max=None,
                            output_dir='output', trials=[trial])
            path = root / 'batch.yaml'
            path.write_text(yaml.safe_dump({key: value for key, value in manifest.items() if key != 'gt_csv'}))
            with self.assertRaisesRegex(ValueError, 'requires exactly'):
                evaluate_batch(path)
            for invalid_gt in (None, 'missing.csv'):
                path.write_text(yaml.safe_dump(dict(manifest, gt_csv=invalid_gt)))
                with self.assertRaisesRegex(ValueError, 'gt_csv'):
                    evaluate_batch(path)
                self.assertFalse((root / 'output').exists())
            for change, message in [({'estimate_time_unit': 'minutes'}, 'estimate_time_unit'),
                                    ({'gt_time_unit': 'minutes'}, 'gt_time_unit'),
                                    ({'time_min': 2, 'time_max': 1}, 'time_min'),
                                    ({'trials': [dict(trial, estimate_time_unit='minutes')]},
                                     'estimate_time_unit')]:
                path.write_text(yaml.safe_dump(dict(manifest, **change)))
                with self.assertRaisesRegex(ValueError, message):
                    evaluate_batch(path)
                self.assertFalse((root / 'output').exists())
            for trials, message in [([], 'non-empty list'), ([trial, trial], 'Duplicate'),
                                    ([trial, dict(trial, label='second', csv='missing.csv')], 'does not exist'),
                                    ([dict(trial, label='../outside')], 'directory name'),
                                    ([dict(trial, group=None)], 'group')]:
                path.write_text(yaml.safe_dump(dict(manifest, trials=trials)))
                with self.assertRaisesRegex(ValueError, message):
                    evaluate_batch(path)
                self.assertFalse((root / 'output').exists())
            path.write_text(yaml.safe_dump(manifest))
            evaluate_batch(path)
            self.assertTrue((root / 'output/trials/trial/statistics.csv').is_file())
            self.assertFalse((root / 'output/comparison').exists())

    def test_group_timeseries_uses_only_common_interval(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, time, error in [('a', [0, 1, 2], [0, 1, 2]),
                                      ('b', [0.5, 1.5, 2.5], [2, 4, 6])]:
                trial = root / name
                trial.mkdir()
                pd.DataFrame({'timestamp': time, 'position_x_error': error}).to_csv(
                    trial / 'pose_errors.csv', index=False)
            time, values = aggregate_group_errors([root / 'a', root / 'b'],
                                                  'pose_errors.csv', origin=0)
            np.testing.assert_allclose(time, [0.5, 2])
            mean, std = values['position_x_error']
            np.testing.assert_allclose(mean, [1.25, 3.5])
            np.testing.assert_allclose(std, [0.75, 1.5])

    def test_identical_motion_and_slerp_wrap(self):
        gt = trajectory([0, 2], rotation=Rotation.from_euler('z', [170, 190], degrees=True))
        est = trajectory([0, 1, 2], rotation=Rotation.from_euler('z', [170, 180, 190], degrees=True))
        selected, truth = synchronize(est, gt)
        pose, motion = compute_errors(selected, truth, DEFAULTS)
        np.testing.assert_allclose(pose.attitude_angle_error, 0, atol=1e-12)
        np.testing.assert_allclose(motion.angular_velocity_z_gt_world, 10, atol=1e-12)
        np.testing.assert_allclose(motion.angular_velocity_error_norm, 0, atol=1e-12)
        np.testing.assert_allclose(motion.velocity_x_est_world, 1)
        np.testing.assert_allclose(motion.timestamp, [0.5, 1.5])

    def test_known_pose_and_velocity_errors_in_body(self):
        gt = trajectory([0, 1, 2], position=np.zeros((3, 3)),
                        rotation=Rotation.from_euler('z', [90, 90, 90], degrees=True))
        est = trajectory([0, 1, 2], position=[[1, 0, 0], [2, 0, 0], [3, 0, 0]],
                         rotation=Rotation.from_euler('z', [100, 110, 120], degrees=True))
        pose, motion = compute_errors(est, gt, DEFAULTS)
        np.testing.assert_allclose(pose.position_y_error, [-1, -2, -3])
        np.testing.assert_allclose(pose.attitude_angle_error, [10, 20, 30], atol=1e-12)
        np.testing.assert_allclose(motion.velocity_y_error, -1)
        np.testing.assert_allclose(motion.angular_velocity_z_error, 10)

    def test_rigid_alignment_recovers_transform(self):
        est = trajectory([0, 1, 2, 3], position=[[0, 0, 0], [1, 0, 0], [1, 1, 0], [1, 1, 1]])
        rotation = Rotation.from_euler('xyz', [20, 30, 70], degrees=True)
        gt = trajectory(est.time, rotation.apply(est.position) + [4, -2, 3], rotation * est.rotation)
        for method in ('initial', 'se3'):
            aligned, _ = align(est, gt, method)
            np.testing.assert_allclose(aligned.position, gt.position, atol=1e-12)
            np.testing.assert_allclose((aligned.rotation.inv() * gt.rotation).magnitude(), 0, atol=1e-12)
        with self.assertRaisesRegex(ValueError, 'non-collinear'):
            align(trajectory([0, 1, 2]), trajectory([0, 1, 2]), 'se3')

    def test_interval_controls_statistics_and_excludes_outlier(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            gt = trajectory([0, 1, 2, 3, 4])
            est = trajectory([0, 1, 2, 3, 4], position=[[99, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0], [99, 0, 0]])
            write_csv(root / 'gt.csv', gt, 1e9)
            write_csv(root / 'est.csv', est)
            config = dict(gt_csv=str(root / 'gt.csv'), time_min=1, time_max=3)
            pose, motion, stats, metadata = evaluate(root / 'est.csv', root / 'evaluation', config)
            np.testing.assert_allclose(stats.rmse, 0)
            self.assertEqual(pose.timestamp.tolist(), [1, 2, 3])
            self.assertEqual(motion.timestamp.tolist(), [1.5, 2.5])
            self.assertEqual(metadata['excluded_pose_count'], 2)
            self.assertEqual(len(json.loads((root / 'evaluation/metadata.json').read_text())['gt_sha256']), 64)
            with self.assertRaises(FileExistsError):
                evaluate(root / 'est.csv', root / 'evaluation', config)

    def test_validation_and_legacy_euler_gt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = trajectory([1, 2, 3])
            for unit, scale in [('s', 1), ('ms', 1e3), ('us', 1e6), ('ns', 1e9)]:
                write_csv(root / 'pose.csv', data, scale)
                np.testing.assert_allclose(load_trajectory(root / 'pose.csv', unit).time, data.time)
            frame = pd.read_csv(root / 'pose.csv').drop(columns=['q_w_b_' + a for a in 'xyzw'])
            for axis in ('roll', 'pitch', 'yaw'):
                frame[axis + '_deg'] = 0
            frame.to_csv(root / 'pose.csv', index=False)
            self.assertEqual(len(load_trajectory(root / 'pose.csv', 'ns', allow_euler=True).time), 3)
            frame['timestamp'] = [1, 1, 2]
            frame.to_csv(root / 'pose.csv', index=False)
            with self.assertRaisesRegex(ValueError, 'strictly increasing'):
                load_trajectory(root / 'pose.csv', allow_euler=True)
            write_csv(root / 'pose.csv', data)
            frame = pd.read_csv(root / 'pose.csv')
            frame.loc[0, 'p_w_b_x'] = np.inf
            frame.to_csv(root / 'pose.csv', index=False)
            with self.assertRaisesRegex(ValueError, 'finite'):
                load_trajectory(root / 'pose.csv')
            with self.assertRaisesRegex(ValueError, 'at least two'):
                synchronize(trajectory([0, 1]), trajectory([2, 3]))
            (root / 'config.yaml').write_text('gt_csv: pose.csv\ngt_time_unit: s\n')
            self.assertEqual(load_settings(root / 'config.yaml')['gt_csv'], str(root / 'pose.csv'))

    def test_comparison_groups_trials_and_rejects_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            gt = trajectory([0, 1, 2])
            write_csv(root / 'gt.csv', gt, 1e9)
            for index, offset in enumerate([1, 3]):
                est = trajectory(gt.time, gt.position + [offset, 0, 0])
                write_csv(root / f'est{index}.csv', est)
                evaluate(root / f'est{index}.csv', root / f'eval{index}', {'gt_csv': str(root / 'gt.csv')})
            _, summary = compare([root / 'eval0', root / 'eval1'], root / 'comparison',
                                 ['trial1', 'trial2'], ['method', 'method'])
            row = summary[summary.metric == 'position_error_norm'].iloc[0]
            self.assertEqual((row.trial_count, row.rmse_mean, row.rmse_std), (2, 2, 1))
            metadata_path = root / 'eval1/metadata.json'
            metadata = json.loads(metadata_path.read_text())
            metadata['start_s'] = 0.005
            metadata['end_s'] = 1.995
            metadata_path.write_text(json.dumps(metadata))
            compare([root / 'eval0', root / 'eval1'], root / 'small_endpoint_offset')
            coverage = json.loads((root / 'small_endpoint_offset/comparison_metadata.json').read_text())
            self.assertGreaterEqual(coverage['interval_coverage']['common_fraction'], 0.99)
            metadata['end_s'] = 1
            metadata_path.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'Incompatible'):
                compare([root / 'eval0', root / 'eval1'], root / 'bad')
            self.assertFalse((root / 'bad').exists())
            metadata['end_s'] = 1.97
            metadata_path.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'below 99.0%'):
                compare([root / 'eval0', root / 'eval1'], root / 'strict',
                        min_common_interval_fraction=0.99)
            compare([root / 'eval0', root / 'eval1'], root / 'default')

    def test_cli_evaluation_comparison_plots_and_legacy(self):
        with tempfile.TemporaryDirectory(prefix='trajectory evaluation ') as directory:
            root = Path(directory)
            write_csv(root / 'gt.csv', trajectory([0, 1, 2]), 1e9)
            write_csv(root / 'odom_001.csv', trajectory([0, 1, 2]))
            env = {**os.environ, 'MPLCONFIGDIR': str(root / 'mpl')}
            def run(script, *arguments):
                result = subprocess.run([sys.executable, str(ROOT / 'slam_evaluation' / script), *map(str, arguments)],
                                        cwd=root, env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            for index in range(2):
                run('cli_odom.py', root / 'odom_001.csv', '--gt', root / 'gt.csv',
                    '--output-dir', root / f'eval{index}', '--plot')
            self.assertEqual(len(list((root / 'eval0/plots').glob('*.svg'))), 8)
            run('cli_compare.py', root / 'eval0', root / 'eval1', '--output-dir', root / 'comparison', '--plot')
            self.assertTrue((root / 'comparison/comparison.svg').exists())
            self.assertTrue((root / 'comparison/group_statistics.svg').exists())
            run('cli_compare.py', '--output-dir', root / 'comparison', '--plots-only')
            self.assertTrue(list((root / 'comparison').glob('group_timeseries_*_pose.svg')))
            self.assertTrue((root / 'comparison/comparison_timeseries_pose.svg').is_file())
            self.assertTrue((root / 'comparison/comparison_timeseries_motion.svg').is_file())
            self.assertTrue((root / 'comparison/comparison_viewer.html').is_file())
            run('cli_odom.py', root / 'odom_001.csv', '--plot')
            self.assertTrue((root / 'rate_error_001.csv').exists())
            self.assertTrue((root / 'trajectory_001.png').exists())


if __name__ == '__main__':
    unittest.main()
