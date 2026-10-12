"""Whole-trial wall durations recorded by slam_logger, independent of error grids."""
from pathlib import Path
import warnings

import numpy as np
import pandas as pd

RUNTIME_METRICS = ('raw_cloud_to_last_odom_s', 'cloud_to_last_odom_s')


def read_runtime(path):
    """Read one summary row; unavailable or invalid measurements remain missing."""
    values = dict.fromkeys(RUNTIME_METRICS, np.nan)
    if path is None:
        return values
    path = Path(path)
    try:
        table = pd.read_csv(path)
    except FileNotFoundError:
        return values
    except (OSError, ValueError, pd.errors.ParserError) as error:
        warnings.warn(f'Cannot read runtime summary {path}: {error}', stacklevel=2)
        return values
    if len(table) != 1:
        warnings.warn(f'Runtime summary {path} must contain exactly one data row', stacklevel=2)
        return values
    for metric in RUNTIME_METRICS:
        if metric not in table or pd.isna(table[metric].iloc[0]):
            continue
        try:
            value = float(table[metric].iloc[0])
        except (TypeError, ValueError):
            value = np.nan
        if not np.isfinite(value) or value < 0:
            warnings.warn(f'Invalid runtime {metric} in {path}; treating as missing', stacklevel=2)
            continue
        # The logger's historical zero sentinel also covers an absent cloud topic.
        if metric == 'cloud_to_last_odom_s' and value == 0:
            continue
        values[metric] = value
    return values


def load_trial_runtime(odom_path):
    """Match only the logger naming convention, never another trial's summary."""
    odom_path = Path(odom_path)
    suffix = odom_path.stem[len('odom_'):] if odom_path.stem.startswith('odom_') else ''
    source = odom_path.with_name(f'summary_runtime_{suffix}.csv') if suffix else None
    values = read_runtime(source)
    metadata = dict(source_csv=str(source) if source is not None else None,
                    scope='whole_trial', clock='logger_wall_time',
                    available_metrics=[key for key, value in values.items() if np.isfinite(value)])
    return pd.DataFrame([values]), metadata


def summarize_runtime_groups(trials):
    """Give each available trial equal weight; use population standard deviation."""
    long = trials.melt(id_vars=['label', 'group'], value_vars=list(RUNTIME_METRICS),
                       var_name='metric', value_name='value')
    summary = long.groupby(['group', 'metric'], sort=False).agg(
        trial_count=('value', 'size'), valid_trial_count=('value', 'count'),
        mean=('value', 'mean'), std=('value', lambda values: values.std(ddof=0)),
        min=('value', 'min'), max=('value', 'max')).reset_index()
    summary.insert(2, 'unit', 's')
    return summary
