"""Build a standalone browser viewer from saved group error series."""
import json
from pathlib import Path

import pandas as pd


TEMPLATE = Path(__file__).with_name('comparison_viewer.html')
MAX_VIEWER_POINTS = 600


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
            indices = [round(index * (len(grid) - 1) / (count - 1))
                       for index in range(count)]
            item['series'][kind] = {
                'time': grid[indices].tolist(),
                'metrics': {metric: {'mean': mean[indices].tolist(),
                                     'std': std[indices].tolist()}
                            for metric, (mean, std) in aggregate.items()},
            }
    metrics = [
        {'name': name, 'kind': kind, 'unit': units[name]}
        for kind, entries in series.items()
        for name in entries[0][2]
    ]
    payload = json.dumps({'groups': list(groups.values()), 'metrics': metrics,
                          'statistics': statistics.to_dict('records')},
                         ensure_ascii=False, allow_nan=False).replace('<', '\\u003c')
    html = TEMPLATE.read_text(encoding='utf-8').replace('/* DATA_PLACEHOLDER */', payload)
    (output / 'comparison_viewer.html').write_text(html, encoding='utf-8')
