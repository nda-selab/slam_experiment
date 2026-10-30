import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

from slam_evaluation.runtime import summarize_runtime_groups
from slam_evaluation.viewer import write_comparison_viewer


class RuntimeViewerTests(unittest.TestCase):
    def render(self, output):
        pd.DataFrame([dict(group='NA', metric='position_x_error', unit='m')]).to_csv(
            output / 'group_statistics.csv', index=False)
        write_comparison_viewer({'pose': [('NA', np.array([0, 1]),
            {'position_x_error': (np.zeros(2), np.zeros(2))})]}, output)
        html = (output / 'comparison_viewer.html').read_text()
        payload = html.split('<script id="plot-data" type="application/json">', 1)[1].split('</script>', 1)[0]
        return html, json.loads(payload)

    def test_runtime_csv_values_labels_and_missing_values_are_embedded_safely(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            label = '</script><script>alert(1)</script>'
            trials = pd.DataFrame([
                dict(label='001', group='NA', raw_cloud_to_last_odom_s=10, cloud_to_last_odom_s=8),
                dict(label=label, group='NA', raw_cloud_to_last_odom_s=14, cloud_to_last_odom_s=np.nan),
                dict(label='003', group='missing', raw_cloud_to_last_odom_s=np.nan, cloud_to_last_odom_s=np.nan)])
            trials.to_csv(output / 'trial_runtime_statistics.csv', index=False)
            summarize_runtime_groups(trials).to_csv(output / 'group_runtime_statistics.csv', index=False)
            html, payload = self.render(output)
            self.assertNotIn(label, html)
            self.assertNotIn('/* RUNTIME_SCRIPT */', html)
            self.assertNotIn('/* STATISTICS_SCRIPT */', html)
            self.assertIn('id="summary-panel"', html)
            self.assertIn('function initStatisticsViewer', html)
            self.assertEqual(payload['runtime']['trials'][0]['label'], '001')
            self.assertEqual(payload['runtime']['trials'][0]['group'], 'NA')
            self.assertEqual(payload['runtime']['trials'][1]['label'], label)
            self.assertIsNone(payload['runtime']['trials'][1]['cloud_to_last_odom_s'])
            row = payload['runtime']['statistics'][0]
            self.assertEqual((row['mean'], row['std'], row['valid_trial_count']), (12, 2, 2))
            missing = next(row for row in payload['runtime']['statistics'] if row['group'] == 'missing')
            self.assertIsNone(missing['mean'])
            self.assertIsNone(missing['std'])
            self.assertEqual(missing['valid_trial_count'], 0)

    def test_old_comparison_without_runtime_csv_still_generates_html(self):
        with tempfile.TemporaryDirectory() as directory:
            html, payload = self.render(Path(directory))
            self.assertEqual(payload['runtime'], dict(trials=[], statistics=[]))
            self.assertIn('id="runtime-panel"', html)
            self.assertIn('実時間の記録がありません', html)
            self.assertEqual(payload['groups'][0]['series']['pose']['time'], [0, 1])


if __name__ == '__main__':
    unittest.main()
