import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd
import yaml

from slam_evaluation.runtime import load_trial_runtime, read_runtime


ROOT = Path(__file__).resolve().parents[1]


def write_trajectory(path):
    pd.DataFrame(dict(timestamp=[0, 1, 2, 3], p_w_b_x=[0, 1, 2, 3],
                      p_w_b_y=0, p_w_b_z=0, q_w_b_x=0, q_w_b_y=0,
                      q_w_b_z=0, q_w_b_w=1)).to_csv(path, index=False)


class EvaluationRuntimeTests(unittest.TestCase):
    def run_cli(self, script, *args):
        result = subprocess.run([sys.executable, str(ROOT / 'slam_evaluation' / script),
                                 *map(str, args)], cwd='/tmp', capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_single_cli_matches_suffix_and_preserves_whole_trial_duration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_trajectory(root / 'odom_002.csv')
            write_trajectory(root / 'gt.csv')
            (root / 'summary_runtime_001.csv').write_text(
                'raw_cloud_to_last_odom_s,cloud_to_last_odom_s\n999,998\n')
            (root / 'summary_runtime_002.csv').write_text(
                'raw_cloud_to_last_odom_s,cloud_to_last_odom_s,wall_elapsed_s\n20,18,30\n')
            self.run_cli('cli_odom.py', root / 'odom_002.csv', '--gt', root / 'gt.csv',
                         '--gt-time-unit', 's', '--time-min', 1, '--time-max', 2,
                         '--output-dir', root / 'evaluation')
            runtime = pd.read_csv(root / 'evaluation/runtime_statistics.csv').iloc[0]
            self.assertEqual(runtime.to_dict(), dict(raw_cloud_to_last_odom_s=20,
                                                    cloud_to_last_odom_s=18))
            metadata = json.loads((root / 'evaluation/metadata.json').read_text())
            self.assertEqual((metadata['start_s'], metadata['end_s']), (1, 2))
            self.assertEqual(metadata['runtime']['scope'], 'whole_trial')
            self.assertEqual(metadata['runtime']['source_csv'], str(root / 'summary_runtime_002.csv'))
            errors = pd.read_csv(root / 'evaluation/statistics.csv')
            self.assertTrue((errors.rmse == 0).all())

    def test_batch_and_saved_comparison_with_missing_and_legacy_trials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_trajectory(root / 'gt.csv')
            (root / 'settings.yaml').write_text('alignment: none\n')
            trials = []
            # Two valid raw measurements, one legacy cloud-only measurement,
            # one absent file, and a group with no runtime measurements at all.
            summaries = ['raw_cloud_to_last_odom_s,cloud_to_last_odom_s\n10,8\n',
                         'raw_cloud_to_last_odom_s,cloud_to_last_odom_s\n14,0\n',
                         'cloud_to_last_odom_s\n12\n', None, None]
            for index, contents in enumerate(summaries):
                name = f'{index:03d}'
                write_trajectory(root / f'odom_{name}.csv')
                if contents:
                    (root / f'summary_runtime_{name}.csv').write_text(contents)
                trials.append(dict(label=f'trial{index}', group='method' if index < 4 else 'missing',
                                   csv=f'odom_{name}.csv'))
            manifest = dict(evaluation_config='settings.yaml', gt_csv='gt.csv',
                            estimate_time_unit='s', gt_time_unit='s', time_min=0, time_max=3,
                            output_dir='batch', trials=trials)
            (root / 'batch.yaml').write_text(yaml.safe_dump(manifest))
            self.run_cli('cli_batch.py', '--config', root / 'batch.yaml', '--plot')
            output = root / 'batch/comparison'
            html = (output / 'comparison_viewer.html').read_text()
            payload = json.loads(html.split('<script id="plot-data" type="application/json">', 1)[1]
                                 .split('</script>', 1)[0])
            self.assertEqual(len(payload['runtime']['trials']), 5)
            self.assertEqual(payload['runtime']['trials'][0]['raw_cloud_to_last_odom_s'], 10)
            self.assertIsNone(payload['runtime']['trials'][1]['cloud_to_last_odom_s'])
            runtime = pd.read_csv(output / 'trial_runtime_statistics.csv')
            self.assertEqual(runtime.label.tolist(), [trial['label'] for trial in trials])
            np.testing.assert_allclose(runtime.raw_cloud_to_last_odom_s,
                                       [10, 14, np.nan, np.nan, np.nan], equal_nan=True)
            np.testing.assert_allclose(runtime.cloud_to_last_odom_s,
                                       [8, np.nan, 12, np.nan, np.nan], equal_nan=True)
            summary = pd.read_csv(output / 'group_runtime_statistics.csv').set_index(['group', 'metric'])
            for metric, expected in [('raw_cloud_to_last_odom_s', (12, 2, 10, 14)),
                                     ('cloud_to_last_odom_s', (10, 2, 8, 12))]:
                row = summary.loc[('method', metric)]
                self.assertEqual((row.trial_count, row.valid_trial_count, row.unit), (4, 2, 's'))
                self.assertEqual(tuple(row[['mean', 'std', 'min', 'max']]), expected)
                missing = summary.loc[('missing', metric)]
                self.assertEqual((missing.trial_count, missing.valid_trial_count), (1, 0))
                self.assertTrue(missing[['mean', 'std', 'min', 'max']].isna().all())
            self.assertTrue((output / 'group_statistics.csv').is_file())

            # Existing evaluations without the new optional file remain comparable.
            (root / 'batch/trials/trial3/runtime_statistics.csv').unlink()
            for path in list(root.glob('odom_*.csv')) + list(root.glob('summary_runtime_*.csv')):
                path.unlink()
            (root / 'gt.csv').unlink()
            self.run_cli('cli_compare.py', *(root / 'batch/trials' / trial['label'] for trial in trials),
                         '--labels', *(trial['label'] for trial in trials),
                         '--groups', *(trial['group'] for trial in trials),
                         '--output-dir', root / 'comparison')
            pd.testing.assert_frame_equal(runtime, pd.read_csv(root / 'comparison/trial_runtime_statistics.csv'))
            pd.testing.assert_frame_equal(summary, pd.read_csv(
                root / 'comparison/group_runtime_statistics.csv').set_index(['group', 'metric']))

            # A group with a single available measurement has population std=0.
            self.run_cli('cli_compare.py', root / 'batch/trials/trial0', root / 'batch/trials/trial3',
                         '--groups', 'method', 'method', '--output-dir', root / 'single_valid')
            single = pd.read_csv(root / 'single_valid/group_runtime_statistics.csv')
            self.assertEqual(single.valid_trial_count.tolist(), [1, 1])
            self.assertEqual(single['std'].tolist(), [0, 0])

    def test_missing_summary_and_non_logger_filename_do_not_pick_another_trial(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'summary_runtime_001.csv').write_text('cloud_to_last_odom_s\n10\n')
            for name in ('odom_002.csv', 'estimate.csv'):
                with self.subTest(name=name):
                    runtime, metadata = load_trial_runtime(root / name)
                    self.assertTrue(runtime.isna().all().all())
                    self.assertEqual(metadata['available_metrics'], [])

    def test_invalid_values_and_malformed_files_leave_missing_measurements(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'summary_runtime_001.csv'
            for invalid in ('-1', 'inf', 'invalid'):
                with self.subTest(value=invalid):
                    path.write_text(f'raw_cloud_to_last_odom_s,cloud_to_last_odom_s\n{invalid},5\n')
                    with self.assertWarnsRegex(UserWarning, 'Invalid runtime'):
                        values = read_runtime(path)
                    self.assertTrue(np.isnan(values['raw_cloud_to_last_odom_s']))
                    self.assertEqual(values['cloud_to_last_odom_s'], 5)
            for contents in ('', 'cloud_to_last_odom_s\n1\n2\n'):
                path.write_text(contents)
                with self.assertWarns(UserWarning):
                    values = read_runtime(path)
                self.assertTrue(all(np.isnan(value) for value in values.values()))
            path.write_text('raw_cloud_to_last_odom_s,cloud_to_last_odom_s\n0,0\n')
            values = read_runtime(path)
            self.assertEqual(values['raw_cloud_to_last_odom_s'], 0)
            self.assertTrue(np.isnan(values['cloud_to_last_odom_s']))


if __name__ == '__main__':
    unittest.main()
