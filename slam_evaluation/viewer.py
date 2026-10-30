"""Build a standalone browser viewer from saved errors and aligned trajectories."""
import json
from pathlib import Path

import pandas as pd
import numpy as np


TEMPLATE = Path(__file__).with_name('comparison_viewer.html')
TRAJECTORY_SCRIPT = Path(__file__).with_name('trajectory_viewer.js')
RUNTIME_SCRIPT = Path(__file__).with_name('runtime_viewer.js')
STATISTICS_SCRIPT = Path(__file__).with_name('statistics_viewer.js')
MAX_VIEWER_POINTS = 600
MAX_TRAJECTORY_POINTS = 2000


def trajectory_segments(frame, label):
    """Bound display points while keeping breaks, even across skipped rows."""
    positions = frame[[f'position_{axis}_{label}' for axis in 'xyz']].to_numpy()
    valid = np.isfinite(positions).all(axis=1)
    breaks = ((np.diff(frame.segment_id.to_numpy()) != 0)
              | (np.diff(frame.grid_index.to_numpy()) != 1)
              | ~valid[:-1] | ~valid[1:])
    segments = np.r_[0, np.cumsum(breaks)]
    indices = np.linspace(0, len(frame) - 1, min(len(frame), MAX_TRAJECTORY_POINTS), dtype=int)
    result, previous = [], None
    for index in indices:
        if not valid[index]:
            previous = None
            continue
        if previous != segments[index]:
            result.append([])
        result[-1].append(positions[index].tolist())
        previous = segments[index]
    return result


def viewer_trajectories(output, metadata):
    """Reuse comparison APE poses; never substitute independently aligned trials."""
    sources = metadata.get('inputs', [])
    if not sources or not all(source.get('ape_pose_csv') for source in sources):
        return None
    trials, truth = [], None
    for source in sources:
        frame = pd.read_csv(output / source['ape_pose_csv'])
        if truth is None:
            truth = trajectory_segments(frame, 'gt')
        trials.append({'label': source['label'], 'group': source['group'],
                       'segments': trajectory_segments(frame, 'est'), 'point_count': len(frame)})
    return {'gt': truth, 'trials': trials, 'max_points': MAX_TRAJECTORY_POINTS,
            'alignment': metadata.get('ape_coverage', {}).get('alignment', 'unknown')}


def viewer_values(values, indices):
    result = []
    for offset, index in enumerate(indices):
        previous = indices[max(0, offset - 1)]
        # A skipped missing interval must still break the rendered line.
        valid = np.isfinite(values[index]) and np.isfinite(values[previous + 1:index]).all()
        result.append(float(values[index]) if valid else None)
    return result


def viewer_runtime(output):
    """Embed saved runtime tables, preserving labels and JSON null for missing values."""
    result = {}
    for key, filename, numeric in (
            ('trials', 'trial_runtime_statistics.csv',
             ('raw_cloud_to_last_odom_s', 'cloud_to_last_odom_s')),
            ('statistics', 'group_runtime_statistics.csv',
             ('trial_count', 'valid_trial_count', 'mean', 'std', 'min', 'max'))):
        path = output / filename
        if not path.exists():
            result[key] = []
            continue
        table = pd.read_csv(path, keep_default_na=False, dtype=str)
        for column in numeric:
            table[column] = pd.to_numeric(table[column], errors='coerce')
        table = table.replace([np.inf, -np.inf], np.nan).astype(object)
        result[key] = table.where(pd.notna(table), None).to_dict('records')
    return result


def write_comparison_viewer(series, output):
    """Embed bounded plot data in a local HTML file for selective viewing."""
    output = Path(output)
    statistics = pd.read_csv(output / 'group_statistics.csv', keep_default_na=False)
    units = statistics.drop_duplicates('metric').set_index('metric')['unit'].to_dict()
    groups = {}
    for kind, entries in series.items():
        for group, grid, aggregate in entries:
            item = groups.setdefault(group, {'name': group, 'series': {}})
            count = min(MAX_VIEWER_POINTS, len(grid))
            indices = ([0] if count == 1 else
                       [round(index * (len(grid) - 1) / (count - 1)) for index in range(count)])
            item['series'][kind] = {
                'time': grid[indices].tolist(),
                'metrics': {metric: {'mean': viewer_values(mean, indices),
                                     'std': viewer_values(std, indices)}
                            for metric, (mean, std) in aggregate.items()},
            }
    metrics = [
        {'name': name, 'kind': kind, 'unit': units[name]}
        for kind, entries in series.items()
        for name in entries[0][2]
    ]
    metadata_path = output / 'comparison_metadata.json'
    metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
    resolved_output = output.resolve()
    comparison_name = (resolved_output.parent.name if resolved_output.name == 'comparison'
                       else resolved_output.name)
    payload = json.dumps({'comparison_name': comparison_name,
                          'groups': list(groups.values()), 'metrics': metrics,
                          'statistics': statistics.to_dict('records'),
                          'runtime': viewer_runtime(output),
                          'trajectories': viewer_trajectories(output, metadata),
                          'rpe': metadata.get('rpe_coverage'), 'ape': metadata.get('ape_coverage')},
                         ensure_ascii=False, allow_nan=False).replace('<', '\\u003c')
    html = TEMPLATE.read_text(encoding='utf-8').replace('/* DATA_PLACEHOLDER */', payload)
    html = html.replace('/* TRAJECTORY_SCRIPT */', TRAJECTORY_SCRIPT.read_text(encoding='utf-8'))
    html = html.replace('/* RUNTIME_SCRIPT */', RUNTIME_SCRIPT.read_text(encoding='utf-8'))
    html = html.replace('/* STATISTICS_SCRIPT */', STATISTICS_SCRIPT.read_text(encoding='utf-8'))
    (output / 'comparison_viewer.html').write_text(html, encoding='utf-8')
