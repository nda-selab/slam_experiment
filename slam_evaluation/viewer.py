"""Build a standalone browser viewer from saved group error series."""
import json
from pathlib import Path

import pandas as pd
import numpy as np


TEMPLATE = Path(__file__).with_name('comparison_viewer.html')
MAX_VIEWER_POINTS = 600


def viewer_values(values, indices):
    result = []
    for offset, index in enumerate(indices):
        previous = indices[max(0, offset - 1)]
        # A skipped missing interval must still break the rendered line.
        valid = np.isfinite(values[index]) and np.isfinite(values[previous + 1:index]).all()
        result.append(float(values[index]) if valid else None)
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
    payload = json.dumps({'groups': list(groups.values()), 'metrics': metrics,
                          'statistics': statistics.to_dict('records'),
                          'rpe': metadata.get('rpe_coverage'), 'ape': metadata.get('ape_coverage')},
                         ensure_ascii=False, allow_nan=False).replace('<', '\\u003c')
    html = TEMPLATE.read_text(encoding='utf-8').replace('/* DATA_PLACEHOLDER */', payload)
    (output / 'comparison_viewer.html').write_text(html, encoding='utf-8')
