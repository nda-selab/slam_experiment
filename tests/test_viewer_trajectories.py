import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

from slam_evaluation.viewer import MAX_TRAJECTORY_POINTS, trajectory_segments, write_comparison_viewer


def poses(count):
    frame = pd.DataFrame({'grid_index': np.arange(count), 'segment_id': np.zeros(count, dtype=int)})
    for label in ('est', 'gt'):
        for axis in 'xyz':
            frame[f'position_{axis}_{label}'] = np.arange(count, dtype=float)
    return frame


class TrajectoryViewerTests(unittest.TestCase):
    def test_downsampling_keeps_endpoints_and_breaks_over_skipped_gaps(self):
        frame = poses(MAX_TRAJECTORY_POINTS * 3)
        frame.loc[4:, 'segment_id'] = 1
        frame.loc[10:, 'grid_index'] += 2
        frame.loc[20, 'position_x_est'] = np.nan
        result = trajectory_segments(frame, 'est')
        points = [point for segment in result for point in segment]
        self.assertLessEqual(len(points), MAX_TRAJECTORY_POINTS)
        self.assertEqual(points[0], [0, 0, 0])
        self.assertEqual(points[-1], [len(frame) - 1] * 3)
        self.assertEqual(len(result), 4)
        for segment in result:
            start, end = segment[0][0], segment[-1][0]
            for boundary in (4, 10, 20):
                self.assertFalse(start < boundary <= end)
        json.dumps(result, allow_nan=False)

    def test_singletons_and_empty_or_nonfinite_positions(self):
        self.assertEqual(trajectory_segments(poses(0), 'gt'), [])
        self.assertEqual(trajectory_segments(poses(1), 'gt'), [[[0, 0, 0]]])
        frame = poses(3)
        frame.loc[1, 'position_z_gt'] = np.inf
        self.assertEqual(trajectory_segments(frame, 'gt'), [[[0, 0, 0]], [[2, 2, 2]]])

    def test_html_embeds_saved_coordinates_and_safe_trial_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            label = '</script><script>alert(1)</script>'
            pd.DataFrame([{'group': 'method', 'metric': 'position_x_error', 'unit': 'm'}]).to_csv(
                output / 'group_statistics.csv', index=False)
            frame = poses(3)
            frame.loc[2, 'segment_id'] = 1
            frame.to_csv(output / 'pose.csv', index=False)
            (output / 'comparison_metadata.json').write_text(json.dumps({
                'inputs': [{'label': label, 'group': 'method', 'ape_pose_csv': 'pose.csv'}],
                'ape_coverage': {'alignment': 'se3'}}))
            series = {'pose': [('method', np.arange(3), {'position_x_error': (np.zeros(3), np.zeros(3))})]}
            write_comparison_viewer(series, output)
            html = (output / 'comparison_viewer.html').read_text()
            payload = html.split('<script id="plot-data" type="application/json">', 1)[1].split('</script>', 1)[0]
            trajectories = json.loads(payload)['trajectories']
            self.assertNotIn(label, html)
            self.assertNotIn('/* TRAJECTORY_SCRIPT */', html)
            self.assertEqual(trajectories['trials'][0]['label'], label)
            self.assertEqual(trajectories['alignment'], 'se3')
            self.assertEqual(trajectories['gt'], [[[0, 0, 0], [1, 1, 1]], [[2, 2, 2]]])
            self.assertEqual(trajectories['trials'][0]['segments'], trajectories['gt'])


if __name__ == '__main__':
    unittest.main()
