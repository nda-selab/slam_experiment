"""Compare compatible saved evaluations; preserve trial and group statistics."""
import json
from pathlib import Path

import pandas as pd
import yaml

MIN_COMMON_INTERVAL_FRACTION = 0.98


def summarize_groups(trials):
    """Summarize trial-level errors with equal weight within each group."""
    grouped = trials.groupby(['group', 'metric', 'unit', 'frame'], sort=False)
    return grouped.agg(trial_count=('rmse', 'size'),
                       rmse_mean=('rmse', 'mean'),
                       rmse_std=('rmse', lambda x: x.std(ddof=0)),
                       rmse_min=('rmse', 'min'), rmse_max=('rmse', 'max'),
                       mae_mean=('mae', 'mean'),
                       mae_std=('mae', lambda x: x.std(ddof=0)),
                       mae_min=('mae', 'min'), mae_max=('mae', 'max')).reset_index()


def compare(directories, output, labels=None, groups=None,
            min_common_interval_fraction=MIN_COMMON_INTERVAL_FRACTION):
    if len(directories) < 2:
        raise ValueError('At least two evaluation directories are required')
    if (isinstance(min_common_interval_fraction, bool)
            or not isinstance(min_common_interval_fraction, (int, float))
            or not 0 < min_common_interval_fraction <= 1):
        raise ValueError('min_common_interval_fraction must be greater than 0 and at most 1')
    labels = labels or [str(Path(path)) for path in directories]
    groups = groups or labels
    if len(labels) != len(directories) or len(groups) != len(directories) or len(set(labels)) != len(labels):
        raise ValueError('Provide one unique label and one group per input')
    tables, reference, metric_reference, sources, intervals = [], None, None, [], []
    for directory, label, group in zip(directories, labels, groups):
        directory = Path(directory)
        config = yaml.safe_load((directory / 'evaluation_config.yaml').read_text())
        metadata = json.loads((directory / 'metadata.json').read_text())
        # Encoding units and file location do not change evaluation semantics.
        signature = {key: value for key, value in config.items()
                     if key not in ('gt_csv', 'estimate_time_unit', 'gt_time_unit')}
        signature.update({key: metadata[key] for key in ('schema_version', 'gt_sha256',
                                                         'statistics_weighting')})
        if reference is not None and reference != signature:
            raise ValueError(f'Incompatible settings or GT: {directory}')
        reference = signature
        table = pd.read_csv(directory / 'statistics.csv')
        identity = table[['metric', 'unit', 'frame']].to_dict('records')
        if metric_reference is not None and identity != metric_reference:
            raise ValueError(f'Incompatible metric schema: {directory}')
        metric_reference = identity
        table.insert(0, 'group', group)
        table.insert(0, 'label', label)
        tables.append(table)
        intervals.append((metadata['start_s'], metadata['end_s']))
        sources.append(dict(directory=str(directory.resolve()), label=label, group=group,
                            start_s=metadata['start_s'], end_s=metadata['end_s']))
    union_start = min(start for start, _ in intervals)
    union_end = max(end for _, end in intervals)
    common_start = max(start for start, _ in intervals)
    common_end = min(end for _, end in intervals)
    common_fraction = max(0.0, common_end - common_start) / (union_end - union_start)
    if common_fraction < min_common_interval_fraction:
        raise ValueError(f'Incompatible actual evaluation intervals: common coverage '
                         f'{common_fraction:.1%} is below {min_common_interval_fraction:.1%}')
    trials = pd.concat(tables, ignore_index=True)
    # Every trial has equal weight; sample counts are not pooled.
    summary = summarize_groups(trials)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    trials.to_csv(output / 'trial_statistics.csv', index=False)
    summary.to_csv(output / 'group_statistics.csv', index=False)
    interval_coverage = dict(common_start_s=common_start, common_end_s=common_end,
                             union_start_s=union_start, union_end_s=union_end,
                             common_fraction=common_fraction,
                             minimum_common_fraction=min_common_interval_fraction)
    (output / 'comparison_metadata.json').write_text(json.dumps(dict(
        inputs=sources, compatibility=reference, interval_coverage=interval_coverage), indent=2) + '\n')
    return trials, summary
