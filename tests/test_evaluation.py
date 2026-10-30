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
from slam_evaluation.ape import APE_METRICS, evaluate_ape_samples, sample_ape
from slam_evaluation.batch import evaluate_batch
from slam_evaluation.comparison import compare
from slam_evaluation.evaluator import DEFAULTS, evaluate, load_settings
from slam_evaluation.io import Trajectory, load_trajectory
from slam_evaluation.metrics import compute_errors
from slam_evaluation.plotter import (aggregate_ape_errors, aggregate_group_errors,
                                     aggregate_rpe_errors, time_grid_plot_frame)
from slam_evaluation.rpe import RPE_COMPONENT_UNITS, RPE_UNITS, compute_rpe
from slam_evaluation.statistics import summarize_rpe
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
    def test_ape_uniform_times_ignore_changing_output_density(self):
        origin = 1_700_000_000.0
        gt_time = np.linspace(0, 4, 81)
        gt = trajectory(origin + gt_time, np.zeros((len(gt_time), 3)))
        outputs = []
        for time in (np.linspace(0, 4, 41),
                     np.r_[0, np.arange(0.037, 2, 0.1), np.arange(2, 4, 0.01), 4]):
            est = trajectory(origin + time, np.column_stack([time, np.zeros((len(time), 2))]),
                             Rotation.from_euler('z', 10 * time, degrees=True))
            samples, metadata = sample_ape(est, gt, DEFAULTS)
            pose, _ = evaluate_ape_samples(samples, DEFAULTS)
            outputs.append(pose)
            expected = np.arange(41) * 0.1
            np.testing.assert_allclose(pose.position_error_norm, expected, atol=3e-7)
            np.testing.assert_allclose(pose.attitude_angle_error, 10 * expected, atol=3e-6)
            self.assertAlmostEqual(pose.position_error_norm.mean(), 2, places=6)
            self.assertEqual(metadata['valid_point_count'], 41)
            self.assertEqual(metadata['valid_fraction'], 1)
        np.testing.assert_array_equal(outputs[0].timestamp, outputs[1].timestamp)
        np.testing.assert_allclose(outputs[0][APE_METRICS], outputs[1][APE_METRICS], atol=3e-6)

    def test_ape_alignment_fits_uniform_grid_for_all_methods(self):
        knots = np.arange(5.)
        vertices = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [2, 1, 1], [2, 2, 1.]])
        gt = trajectory(knots, vertices)
        warp = Rotation.from_euler('xyz', [10, 20, 30], degrees=True)
        reference = {}
        for time in (np.linspace(0, 4, 41),
                     np.unique(np.r_[knots, np.arange(0.03, 3, 0.1), np.arange(3, 4, 0.01)])):
            position = np.column_stack([np.interp(time, knots, vertices[:, i]) for i in range(3)])
            position[:, 0] += 0.1 * time
            est = trajectory(time, warp.apply(position) + [3, 2, 1],
                             warp * Rotation.identity(len(time)))
            for method in ('none', 'initial', 'se3'):
                config = {**DEFAULTS, 'alignment': method}
                samples, _ = sample_ape(est, gt, config)
                pose, transform = evaluate_ape_samples(samples, config)
                if method in reference:
                    expected, expected_transform = reference[method]
                    np.testing.assert_allclose(pose[APE_METRICS], expected[APE_METRICS], atol=1e-10)
                    np.testing.assert_allclose(transform['translation_m'], expected_transform['translation_m'], atol=1e-10)
                else:
                    reference[method] = pose, transform

    def test_ape_gap_policy_bounds_and_coarse_plot_grid(self):
        dense = trajectory(np.arange(0, 3.01, 0.25))
        sparse = trajectory([0, 0.5, 1, 2, 2.5, 3])
        config = {**DEFAULTS, 'ape_step_sec': 0.5, 'ape_max_gap_sec': 0.5}
        for estimate, gt in ((dense, sparse), (sparse, dense)):
            samples, metadata = sample_ape(estimate, gt, config)
            self.assertEqual(samples.timestamp.tolist(), [0, 0.5, 1, 2, 2.5, 3])
            self.assertEqual(metadata['excluded_gap_point_count'], 1)
            self.assertAlmostEqual(metadata['valid_fraction'], 6 / 7)
            bounded, _ = sample_ape(estimate, gt, {**config, 'time_min': 0.15, 'time_max': 2.85})
            self.assertEqual(bounded.timestamp.tolist(), [0.5, 1, 2, 2.5])
            samples, _ = sample_ape(estimate, gt, {**config, 'ape_step_sec': 1})
            pose, _ = evaluate_ape_samples(samples, config)
            plotted = time_grid_plot_frame(pose, 1, 0)
            self.assertEqual(plotted.timestamp.tolist(), [0, 1, 1.5, 2, 3])
            self.assertTrue(np.isnan(plotted.loc[1.5, 'position_error_norm']))
        with self.assertRaisesRegex(ValueError, 'No valid APE samples'):
            sample_ape(sparse, dense, {**config, 'time_min': 1.1, 'time_max': 1.9})
        for key in ('ape_step_sec', 'ape_max_gap_sec'):
            for value in (0, -1, True, '1', np.nan, np.inf, None):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    sample_ape(dense, dense, {**config, key: value})

    def test_ape_slerp_wrap_and_single_grid_point(self):
        gt = trajectory([0, 1, 2], rotation=Rotation.from_euler('z', [170, 180, 190], degrees=True))
        time = np.linspace(0, 2, 21)
        estimate = trajectory(time, rotation=Rotation.from_euler('z', 170 + 10 * time, degrees=True))
        samples, _ = sample_ape(estimate, gt, DEFAULTS)
        pose, _ = evaluate_ape_samples(samples, DEFAULTS)
        np.testing.assert_allclose(pose[APE_METRICS], 0, atol=1e-12)
        samples, _ = sample_ape(estimate, gt, {**DEFAULTS, 'ape_step_sec': 3})
        pose, _ = evaluate_ape_samples(samples, {**DEFAULTS, 'alignment': 'initial'})
        self.assertEqual(len(pose), 1)
        np.testing.assert_allclose(pose[APE_METRICS], 0, atol=1e-12)

    def test_ape_comparison_refits_initial_at_common_time_from_saved_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            time = np.arange(0, 4.01, 0.25)
            write_csv(root / 'gt.csv', trajectory(time), 1e9)
            inputs = [root / 'a', root / 'b']
            for index, times in enumerate((time, time[2:])):
                est = trajectory(times)
                est.position[:, 0] += 0.1 * times ** 2
                path = root / f'est{index}.csv'
                write_csv(path, est)
                evaluate(path, inputs[index], {'gt_csv': str(root / 'gt.csv'), 'alignment': 'initial'})
                path.unlink()
            (root / 'gt.csv').unlink()
            trials, summary = compare(inputs, root / 'comparison', groups=['method', 'method'],
                                      min_common_interval_fraction=0.8)
            metadata = json.loads((root / 'comparison/comparison_metadata.json').read_text())
            coverage = metadata['ape_coverage']
            self.assertEqual(coverage['alignment_reference_s'], 0.5)
            self.assertEqual(coverage['common_point_count'], 36)
            self.assertEqual(coverage['trial_valid_point_counts'], [41, 36])
            files = [root / 'comparison' / source['ape_pose_csv'] for source in metadata['inputs']]
            a, b = [pd.read_csv(path) for path in files]
            np.testing.assert_allclose(a[APE_METRICS], b[APE_METRICS], atol=1e-12)
            self.assertAlmostEqual(a.position_error_norm.iloc[0], 0)
            rows = trials[trials.metric == 'position_error_norm']
            self.assertEqual(rows['count'].tolist(), [36, 36])
            old = pd.read_csv(inputs[0] / 'statistics.csv')
            self.assertNotAlmostEqual(old[old.metric == 'position_error_norm'].rmse.iloc[0], rows.rmse.iloc[0])
            self.assertAlmostEqual(summary[summary.metric == 'position_error_norm'].rmse_std.iloc[0], 0)
            grid, aggregate = aggregate_ape_errors(files, 0.1)
            np.testing.assert_allclose(aggregate['position_error_norm'][0], a.position_error_norm)
            write_comparison_viewer({'pose': [('method', grid, aggregate)]}, root / 'comparison')
            html = (root / 'comparison/comparison_viewer.html').read_text()
            payload = html.split('<script id="plot-data" type="application/json">', 1)[1].split('</script>', 1)[0]
            viewer = json.loads(payload)
            self.assertEqual(viewer['ape']['alignment_reference_s'], 0.5)
            trajectories = viewer['trajectories']
            self.assertEqual(trajectories['alignment'], 'initial')
            np.testing.assert_allclose(trajectories['gt'][0], a[[f'position_{axis}_gt' for axis in 'xyz']])
            for trial, frame in zip(trajectories['trials'], (a, b)):
                np.testing.assert_allclose(trial['segments'][0], frame[[f'position_{axis}_est' for axis in 'xyz']])
                self.assertEqual(trial['point_count'], 36)

    def test_ape_comparison_refits_se3_on_common_times(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            time = np.arange(0, 4.01, 0.1)
            vertices = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [2, 1, 1], [2, 2, 1.]])
            position = np.column_stack([np.interp(time, np.arange(5), vertices[:, i]) for i in range(3)])
            write_csv(root / 'gt.csv', trajectory(time, position), 1e9)
            inputs = [root / 'a', root / 'b']
            for index, start in enumerate((0, 5)):
                est_position = position[start:].copy()
                if index == 0:
                    est_position[:5, 0] += np.linspace(1, 0.2, 5)
                write_csv(root / f'est{index}.csv', trajectory(time[start:], est_position))
                evaluate(root / f'est{index}.csv', inputs[index],
                         {'gt_csv': str(root / 'gt.csv'), 'alignment': 'se3'})
            trials, _ = compare(inputs, root / 'comparison', min_common_interval_fraction=0.8)
            np.testing.assert_allclose(trials[trials.metric.isin(APE_METRICS)].rmse, 0, atol=1e-10)
            original = pd.read_csv(inputs[0] / 'statistics.csv')
            self.assertGreater(original[original.metric == 'position_error_norm'].rmse.iloc[0], 0.1)
            for key in ('ape_step_sec', 'ape_max_gap_sec'):
                path = inputs[1] / 'evaluation_config.yaml'
                config = yaml.safe_load(path.read_text())
                path.write_text(yaml.safe_dump({**config, key: config[key] * 2}))
                with self.assertRaisesRegex(ValueError, 'Incompatible settings'):
                    compare(inputs, root / 'bad_settings', min_common_interval_fraction=0.8)
                path.write_text(yaml.safe_dump(config))

    def test_ape_comparison_rejects_insufficient_common_valid_times(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            time = np.arange(0, 4.01, 0.1)
            write_csv(root / 'gt.csv', trajectory(time), 1e9)
            inputs = [root / 'a', root / 'b']
            for path, times in zip(inputs, (time, time[(time <= 1) | (time >= 2)])):
                write_csv(root / 'est.csv', trajectory(times))
                evaluate(root / 'est.csv', path, {'gt_csv': str(root / 'gt.csv'),
                                                'ape_max_gap_sec': 0.5, 'rpe_max_gap_sec': 2})
            with self.assertRaisesRegex(ValueError, 'Incompatible valid APE samples'):
                compare(inputs, root / 'rejected')
            compare(inputs, root / 'comparison', min_common_interval_fraction=0.7)
            metadata = json.loads((root / 'comparison/comparison_metadata.json').read_text())
            self.assertEqual(metadata['ape_coverage']['common_point_count'], 32)
            files = [root / 'comparison' / source['ape_pose_csv'] for source in metadata['inputs']]
            grid, aggregate = aggregate_ape_errors(files, 0.1)
            self.assertTrue(np.isnan(aggregate['position_error_norm'][0][(grid > 1) & (grid < 2)]).all())

    def test_rpe_same_time_grid_at_different_frequencies_and_phases(self):
        origin = 1_700_000_000.0
        gt = trajectory(origin + np.linspace(0, 5, 101),
                        position=np.column_stack([np.linspace(0, 5, 101), np.zeros((101, 2))]))
        config = {**DEFAULTS, 'time_min': 0.15, 'time_max': 4.85,
                  'rpe_delta_sec': 0.7, 'rpe_step_sec': 0.2}
        frames = []
        for time in (np.linspace(0, 5, 51),
                     np.r_[0, np.arange(0.023, 5, 0.01), 5]):
            est = trajectory(origin + time, position=np.column_stack([1.2 * time, np.zeros((len(time), 2))]))
            frame, metadata = compute_rpe(est, gt, config)
            frames.append(frame)
            np.testing.assert_allclose(frame.rpe_translation_error, 0.14, atol=5e-7)
            np.testing.assert_allclose(frame.rpe_translation_rate_error, 0.2, atol=1e-6)
            np.testing.assert_allclose(frame.rpe_rotation_error, 0, atol=1e-12)
            self.assertEqual(metadata['valid_pair_count'], 20)
            self.assertEqual(frame.grid_index.tolist(), list(range(1, 21)))
            self.assertTrue((frame.timestamp >= origin + 0.15).all())
            self.assertTrue((frame.timestamp_end <= origin + 4.85).all())
        np.testing.assert_array_equal(frames[0].timestamp, frames[1].timestamp)
        np.testing.assert_allclose(frames[0][list(RPE_UNITS)], frames[1][list(RPE_UNITS)], atol=5e-7)

    def test_rpe_matches_se3_definition_and_is_world_alignment_invariant(self):
        gt = trajectory([0, 0.5, 1], [[1, 2, 3], [2, 4, 3], [3, 5, 4]],
                        Rotation.from_euler('xyz', [[20, 10, 170], [25, 30, -170], [40, 10, -150]], degrees=True))
        est = trajectory(gt.time, [[2, 1, 4], [3, 3, 5], [3, 4, 6]],
                         Rotation.from_euler('xyz', [[10, 5, 160], [30, 25, -160], [45, 20, -130]], degrees=True))
        config = {**DEFAULTS, 'rpe_delta_sec': 0.5, 'rpe_step_sec': 0.5}
        frame, _ = compute_rpe(est, gt, config)
        def matrix(data, index):
            result = np.eye(4)
            result[:3, :3] = data.rotation[index].as_matrix()
            result[:3, 3] = data.position[index]
            return result
        for i in range(2):
            true_motion = np.linalg.inv(matrix(gt, i)) @ matrix(gt, i + 1)
            estimated_motion = np.linalg.inv(matrix(est, i)) @ matrix(est, i + 1)
            error = np.linalg.inv(true_motion) @ estimated_motion
            self.assertAlmostEqual(frame.rpe_translation_error.iloc[i], np.linalg.norm(error[:3, 3]))
            self.assertAlmostEqual(frame.rpe_rotation_error.iloc[i],
                                   np.degrees(Rotation.from_matrix(error[:3, :3]).magnitude()))
            np.testing.assert_allclose(frame[[f'rpe_translation_{a}_error' for a in 'xyz']].iloc[i],
                                       error[:3, 3], atol=1e-12)
            np.testing.assert_allclose(frame[[f'rpe_rotation_vector_{a}_error' for a in 'xyz']].iloc[i],
                                       np.degrees(Rotation.from_matrix(error[:3, :3]).as_rotvec()), atol=1e-12)
        for name, scalar in (('translation', 'translation'), ('rotation_vector', 'rotation')):
            components = frame[[f'rpe_{name}_{a}_error' for a in 'xyz']].to_numpy()
            rates = frame[[f'rpe_{name}_rate_{a}_error' for a in 'xyz']].to_numpy()
            np.testing.assert_allclose(np.linalg.norm(components, axis=1), frame[f'rpe_{scalar}_error'])
            np.testing.assert_allclose(rates, components / 0.5)
            np.testing.assert_allclose(np.linalg.norm(rates, axis=1), frame[f'rpe_{scalar}_rate_error'])
        np.testing.assert_allclose(frame.rpe_rotation_rate_error, frame.rpe_rotation_error / 0.5)
        for method in ('initial', 'se3'):
            aligned, _ = align(est, gt, method)
            other, _ = compute_rpe(aligned, gt, config)
            np.testing.assert_allclose(other[list(RPE_UNITS)], frame[list(RPE_UNITS)], atol=1e-12)

    def test_rpe_signed_components_and_statistics(self):
        gt = trajectory([0, 0.5, 1], np.zeros((3, 3)))
        config = {**DEFAULTS, 'rpe_delta_sec': 0.5, 'rpe_step_sec': 0.5}
        for name, vector in [('translation', np.array([1., -2, 3])),
                             ('rotation_vector', np.array([10., -20, 30]))]:
            position = np.zeros((3, 3))
            rotations = np.zeros((3, 3))
            if name == 'translation':
                position[1] = vector
            else:
                rotations[1] = np.radians(vector)
            est = trajectory(gt.time, position, Rotation.from_rotvec(rotations))
            frame, metadata = compute_rpe(est, gt, config)
            self.assertEqual(metadata['component_frame'], 'gt_body_end')
            self.assertEqual(metadata['rotation_representation'], 'rotation_vector_degrees')
            components = [f'rpe_{name}_{axis}_error' for axis in 'xyz']
            np.testing.assert_allclose(frame[components], [vector, -vector], atol=1e-12)
            stats = summarize_rpe(frame).set_index('metric')
            np.testing.assert_allclose(stats.loc[components, 'mean'], 0, atol=1e-12)
            np.testing.assert_allclose(stats.loc[components, 'rmse'], np.abs(vector), atol=1e-12)
            for axis, expected in zip('xyz', vector):
                row = stats.loc[f'rpe_{name}_rate_{axis}_error']
                self.assertAlmostEqual(row.rmse, abs(expected) * 2)
                self.assertAlmostEqual(row.mae, abs(expected) * 2)
                self.assertEqual(row.frame, 'gt_body_end')
                self.assertEqual(row.unit, 'm/s' if name == 'translation' else 'deg/s')
            # Quaternion sign is a representation choice, not an error sign.
            flipped = trajectory(est.time, est.position, Rotation.from_quat(-est.rotation.as_quat()))
            other, _ = compute_rpe(flipped, gt, config)
            np.testing.assert_allclose(other[list(RPE_UNITS)], frame[list(RPE_UNITS)], atol=1e-12)

    def test_rpe_legacy_scalar_results_remain_comparable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_csv(root / 'gt.csv', trajectory([0, 1, 2]), 1e9)
            write_csv(root / 'est.csv', trajectory([0, 1, 2]))
            inputs = [root / 'a', root / 'b']
            for path in inputs:
                evaluate(root / 'est.csv', path, {'gt_csv': str(root / 'gt.csv')})
            for index, path in enumerate(inputs):
                metadata = json.loads((path / 'metadata.json').read_text())
                metadata['schema_version'] = 3
                metadata['rpe'].pop('component_frame')
                metadata['rpe'].pop('rotation_representation')
                (path / 'metadata.json').write_text(json.dumps(metadata))
                rpe = pd.read_csv(path / 'rpe_errors.csv').drop(columns=list(RPE_COMPONENT_UNITS))
                rpe.to_csv(path / 'rpe_errors.csv', index=False)
                stats = pd.read_csv(path / 'statistics.csv')
                stats[~stats.metric.isin(RPE_COMPONENT_UNITS)].to_csv(path / 'statistics.csv', index=False)
                if index == 0:
                    with self.assertRaisesRegex(ValueError, 'Incompatible settings'):
                        compare(inputs, root / 'mixed_versions')
            trials, _ = compare(inputs, root / 'comparison')
            self.assertEqual(len(trials[trials.metric.str.startswith('rpe_')]), 8)
            common = pd.read_csv(root / 'comparison/rpe_common_pairs.csv').grid_index.to_numpy()
            _, aggregate = aggregate_rpe_errors(inputs, common, 0.1)
            self.assertEqual(len(aggregate), 4)

    def test_rpe_slerp_wrap_and_constant_rotation_drift(self):
        gt = trajectory([0, 1, 2], position=np.zeros((3, 3)),
                        rotation=Rotation.from_euler('z', [170, 180, 190], degrees=True))
        time = np.linspace(0, 2, 21)
        est = trajectory(time, np.zeros((len(time), 3)),
                         Rotation.from_euler('z', 170 + 15 * time, degrees=True))
        frame, _ = compute_rpe(est, gt, {**DEFAULTS, 'rpe_delta_sec': 0.5})
        np.testing.assert_allclose(frame.rpe_rotation_error, 2.5, atol=1e-12)
        np.testing.assert_allclose(frame.rpe_rotation_rate_error, 5, atol=1e-12)

    def test_rpe_rejects_entire_windows_crossing_source_gaps(self):
        time = np.arange(0, 6.01, 0.25)
        dense = trajectory(time)
        sparse = trajectory(time[(time <= 2) | (time >= 3)])
        config = {**DEFAULTS, 'rpe_max_gap_sec': 0.5, 'rpe_step_sec': 0.5}
        for est, gt in ((sparse, dense), (dense, sparse)):
            frame, metadata = compute_rpe(est, gt, config)
            self.assertEqual(frame.timestamp.tolist(), [0, 0.5, 1, 3, 3.5, 4, 4.5, 5])
            self.assertEqual(metadata['excluded_gap_pair_count'], 3)
            np.testing.assert_allclose(frame[list(RPE_UNITS)], 0, atol=1e-12)
        # Both endpoints can be exact samples while a missing interval lies inside.
        with self.assertRaisesRegex(ValueError, 'No valid RPE pairs'):
            compute_rpe(sparse, dense, {**config, 'rpe_delta_sec': 6})
        with self.assertRaisesRegex(ValueError, 'No valid RPE pairs'):
            compute_rpe(dense, dense, {**config, 'rpe_delta_sec': 7})
        frame, _ = compute_rpe(dense, dense, {**config, 'rpe_delta_sec': 6})
        self.assertEqual(len(frame), 1)
        for key in ('rpe_delta_sec', 'rpe_step_sec', 'rpe_max_gap_sec'):
            for value in (0, -1, True, '1', np.nan, np.inf, None):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    compute_rpe(dense, dense, {**config, key: value})

    def test_per_trial_comparison_preserves_statistics_and_alignment(self):
        from slam_evaluation.plotter import load_group_timeseries
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_csv(root / 'gt.csv', trajectory(np.linspace(0, 6, 61)), 1e9)
            inputs = []
            for index, (start, end) in enumerate(((0, 6), (0.5, 6), (4, 6))):
                time = np.arange(start, end + 0.01, 0.1)
                est = trajectory(time)
                est.position[:, 0] += time ** 2 * 0.1
                write_csv(root / f'est{index}.csv', est)
                inputs.append(root / f'eval{index}')
                evaluate(root / f'est{index}.csv', inputs[-1],
                         {'gt_csv': str(root / 'gt.csv'), 'alignment': 'initial'})
            for count in (2, 3):
                output = root / f'comparison{count}'
                trials, summary = compare(inputs[:count], output,
                                          groups=['method'] * count, comparison_mode='per_trial')
                for index in range(count):
                    original = pd.read_csv(inputs[index] / 'statistics.csv')
                    actual = trials[trials.label == str(inputs[index])].drop(columns=['label', 'group'])
                    pd.testing.assert_frame_equal(actual.reset_index(drop=True), original)
                    pd.testing.assert_frame_equal(pd.read_csv(output / f'ape_pose_errors/{index + 1:04d}.csv'),
                                                  pd.read_csv(inputs[index] / 'pose_errors.csv'))
                expected = trials.groupby('metric').rmse.mean()
                np.testing.assert_allclose(summary.set_index('metric').rmse_mean.loc[expected.index], expected)
                metadata = json.loads((output / 'comparison_metadata.json').read_text())
                self.assertEqual(metadata['comparison_mode'], 'per_trial')
                self.assertEqual(metadata['ape_coverage']['statistics_scope'], 'per_trial')
                self.assertFalse((output / 'ape_common_times.csv').exists())
                series = load_group_timeseries(output)
                self.assertEqual(series['pose'][0][1][0], 0)
                write_comparison_viewer(series, output)
                self.assertTrue((output / 'comparison_viewer.html').is_file())
            with self.assertRaisesRegex(ValueError, 'comparison_mode'):
                compare(inputs, root / 'invalid', comparison_mode='invalid')

    def test_rpe_comparison_uses_common_pairs_and_equal_trial_weights(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_csv(root / 'gt.csv', trajectory(np.linspace(0, 5, 101)), 1e9)
            for index, (time, scale) in enumerate(((np.linspace(0, 5, 51), 1.1),
                                                 (np.linspace(0.2, 5, 481), 1.3))):
                est = trajectory(time)
                est.position[:, 0] += (scale - 1) * time ** 2
                write_csv(root / f'est{index}.csv', est)
                evaluate(root / f'est{index}.csv', root / f'eval{index}', {'gt_csv': str(root / 'gt.csv')})
            inputs = [root / 'eval0', root / 'eval1']
            with self.assertRaisesRegex(ValueError, 'Incompatible'):
                compare(inputs, root / 'rejected')
            trials, summary = compare(inputs, root / 'comparison', groups=['method', 'method'],
                                      min_common_interval_fraction=0.9)
            rows = trials[trials.metric == 'rpe_translation_error']
            self.assertEqual(rows['count'].tolist(), [39, 39])
            base_rmse = np.sqrt(np.mean((2 * np.arange(0.2, 4.01, 0.1) + 1) ** 2))
            np.testing.assert_allclose(rows.rmse, np.array([0.1, 0.3]) * base_rmse, atol=1e-12)
            row = summary[summary.metric == 'rpe_translation_error'].iloc[0]
            self.assertAlmostEqual(row.rmse_mean, 0.2 * base_rmse)
            self.assertAlmostEqual(row.rmse_std, 0.1 * base_rmse)
            original = pd.read_csv(root / 'eval0/statistics.csv')
            self.assertNotAlmostEqual(original[original.metric == 'rpe_translation_error'].rmse.iloc[0],
                                      rows.rmse.iloc[0])
            coverage = json.loads((root / 'comparison/comparison_metadata.json').read_text())['rpe_coverage']
            self.assertEqual(coverage['trial_valid_pair_counts'], [41, 39])
            self.assertEqual(coverage['common_pair_count'], 39)
            for key in ('rpe_delta_sec', 'rpe_step_sec', 'rpe_max_gap_sec'):
                path = root / 'eval1/evaluation_config.yaml'
                config = yaml.safe_load(path.read_text())
                changed = {**config, key: config[key] * 2}
                path.write_text(yaml.safe_dump(changed))
                with self.assertRaisesRegex(ValueError, 'Incompatible settings'):
                    compare(inputs, root / 'bad_settings', min_common_interval_fraction=0.9)
                path.write_text(yaml.safe_dump(config))

    def test_rpe_plot_and_viewer_preserve_gaps_and_single_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            time = np.arange(0, 8.01, 0.25)
            write_csv(root / 'gt.csv', trajectory(time), 1e9)
            time = time[(time <= 3) | (time >= 4)]
            write_csv(root / 'est.csv', trajectory(time))
            inputs = [root / 'a', root / 'b']
            for path in inputs:
                evaluate(root / 'est.csv', path, {'gt_csv': str(root / 'gt.csv'), 'rpe_max_gap_sec': 0.5})
            compare(inputs, root / 'comparison', groups=['method', 'method'])
            evaluate(root / 'gt.csv', root / 'dense',
                     {'gt_csv': str(root / 'gt.csv'), 'estimate_time_unit': 'ns', 'rpe_max_gap_sec': 0.5})
            with self.assertRaisesRegex(ValueError, 'Incompatible valid RPE pairs'):
                compare([inputs[0], root / 'dense'], root / 'different_gaps')
            indices = pd.read_csv(root / 'comparison/rpe_common_pairs.csv').grid_index.to_numpy()
            grid, aggregate = aggregate_rpe_errors(inputs, indices, 0.1)
            mean, _ = aggregate['rpe_translation_error']
            self.assertTrue(np.isnan(mean[(grid > 2) & (grid < 4)]).all())
            self.assertTrue(np.isfinite(mean[(grid <= 2) | (grid >= 4)]).all())
            for selection in (slice(None), slice(0, 1)):
                series = {'rpe': [('method', grid[selection],
                                   {key: (a[selection], b[selection]) for key, (a, b) in aggregate.items()})]}
                write_comparison_viewer(series, root / 'comparison')
                html = (root / 'comparison/comparison_viewer.html').read_text()
                payload = html.split('<script id="plot-data" type="application/json">', 1)[1].split('</script>', 1)[0]
                parsed = json.loads(payload)
                self.assertEqual(parsed['rpe']['delta_sec'], 1)
                values = parsed['groups'][0]['series']['rpe']['metrics']['rpe_translation_error']['mean']
                self.assertEqual(values[0], 0)
                if selection.stop is None:
                    self.assertIn(None, values)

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
            self.assertIsNone(parsed['trajectories'])
            self.assertEqual(parsed['groups'][0]['name'], name)
            self.assertEqual(parsed['statistics'][0]['rmse_mean'], 1.25)
            self.assertEqual(parsed['statistics'][0]['mae_std'], 0.1)
            self.assertEqual(parsed['metrics'][0]['unit'], 'm')
            self.assertEqual(len(parsed['groups'][0]['series']['pose']['time']), 600)
            self.assertEqual(parsed['groups'][0]['series']['pose']['time'][-1], 10)

    def test_batch_cli_relative_paths_groups_and_html_only(self):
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
                            output_dir='../output', comparison_mode='per_trial', trials=[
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
            self.assertEqual(list((root / 'output').rglob('*.svg')), [])
            viewer = root / 'output/comparison/comparison_viewer.html'
            self.assertTrue(viewer.is_file())
            payload = viewer.read_text().split('<script id="plot-data" type="application/json">', 1)[1].split('</script>', 1)[0]
            viewer_data = json.loads(payload)
            self.assertEqual([group['name'] for group in viewer_data['groups']], ['method'])
            self.assertEqual(len(viewer_data['metrics']), 29)
            self.assertEqual(viewer_data['rpe']['common_pair_count'], 11)
            self.assertEqual(viewer_data['rpe']['component_frame'], 'gt_body_end')
            self.assertEqual(viewer_data['rpe']['rotation_representation'], 'rotation_vector_degrees')
            viewer_metrics = {row['name']: row for row in viewer_data['metrics']}
            series = viewer_data['groups'][0]['series']
            for name, unit in RPE_COMPONENT_UNITS.items():
                self.assertEqual(viewer_metrics[name]['unit'], unit)
                self.assertIn(name, series['rpe']['metrics'])
                row = next(row for row in viewer_data['statistics'] if row['metric'] == name)
                self.assertEqual(row['frame'], 'gt_body_end')
            self.assertEqual(viewer_data['ape']['common_point_count'], 21)
            position_stats = next(row for row in viewer_data['statistics']
                                  if row['metric'] == 'position_error_norm')
            self.assertEqual((position_stats['trial_count'], position_stats['rmse_mean'],
                              position_stats['rmse_std']), (2, 2, 1))
            self.assertEqual((position_stats['mae_mean'], position_stats['mae_std'],
                              position_stats['mae_min'], position_stats['mae_max']),
                             (2, 1, 1, 3))
            for axis in 'xyz':
                self.assertIn(f'position_{axis}_error', series['pose']['metrics'])
                self.assertIn(f'velocity_{axis}_error', series['motion']['metrics'])
                self.assertIn(f'angular_velocity_{axis}_error', series['motion']['metrics'])
            np.testing.assert_allclose(series['pose']['metrics']['position_error_norm']['mean'], 2)
            np.testing.assert_allclose(series['pose']['metrics']['position_error_norm']['std'], 1)
            self.assertEqual([trial['label'] for trial in viewer_data['trajectories']['trials']],
                             ['trial0', 'trial1'])
            self.assertFalse((root / 'output/trials/trial0/plots').exists())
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
            evaluate_batch(path, plot=True)
            self.assertTrue((root / 'output/trials/trial/statistics.csv').is_file())
            self.assertFalse((root / 'output/comparison').exists())
            self.assertEqual(list((root / 'output').rglob('*.svg')), [])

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
            np.testing.assert_allclose(pose.timestamp, np.arange(10, 31) * 0.1)
            self.assertEqual(motion.timestamp.tolist(), [1.5, 2.5])
            self.assertEqual(metadata['excluded_pose_count'], 2)
            self.assertEqual(metadata['evaluated_pose_count'], 21)
            self.assertEqual(metadata['evaluated_estimate_pose_count'], 3)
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
                    '--output-dir', root / f'eval{index}', '--rpe-delta-sec', '0.5',
                    '--rpe-step-sec', '0.25', '--rpe-max-gap-sec', '1',
                    '--ape-step-sec', '0.2', '--ape-max-gap-sec', '1', '--plot')
            self.assertEqual(len(list((root / 'eval0/plots').glob('*.svg'))), 9)
            rpe = pd.read_csv(root / 'eval0/rpe_errors.csv')
            np.testing.assert_allclose(rpe.delta_sec, 0.5)
            np.testing.assert_allclose(np.diff(rpe.timestamp), 0.25)
            pose = pd.read_csv(root / 'eval0/pose_errors.csv')
            np.testing.assert_allclose(np.diff(pose.timestamp), 0.2)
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
