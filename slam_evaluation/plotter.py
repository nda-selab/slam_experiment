"""Render saved evaluation tables without recalculating metrics."""
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .rpe import RPE_UNITS
from .ape import APE_METRICS


def time_grid_plot_frame(data, step, origin):
    """Retain missing grid points as NaN so plots never bridge excluded windows."""
    indexed = data.set_index('grid_index')
    indexed = indexed.reindex(np.arange(indexed.index.min(), indexed.index.max() + 1))
    if 'segment_id' in indexed:
        breaks = indexed.index.to_numpy()[1:][np.diff(indexed.segment_id.to_numpy()) > 0]
        # A midpoint NaN breaks a line even if no grid point falls inside a gap.
        indexed = indexed.reindex(indexed.index.union(breaks - 0.5).sort_values())
    indexed['timestamp'] = origin + indexed.index.to_numpy() * step
    return indexed


def aggregate_rpe_errors(directories, common_indices, step):
    frames = [pd.read_csv(Path(directory) / 'rpe_errors.csv').set_index('grid_index')
              .pipe(lambda frame: frame if common_indices is None else frame.loc[common_indices])
              .reset_index() for directory in directories]
    return aggregate_grid_errors(frames, step, [name for name in RPE_UNITS if name in frames[0]],
                                 available_only=common_indices is None)


def aggregate_ape_errors(files, step, available_only=False):
    return aggregate_grid_errors([pd.read_csv(path) for path in files], step, APE_METRICS, available_only)


def aggregate_grid_errors(frames, step, columns, available_only=False):
    frames = [time_grid_plot_frame(frame, step, 0) for frame in frames]
    grid = frames[0].index
    for frame in frames[1:]:
        grid = grid.union(frame.index)
    grid = grid.union(np.arange(grid.min(), grid.max() + 1)).sort_values()
    aggregate = {}
    for column in columns:
        values = pd.concat([frame[column].reindex(grid) for frame in frames], axis=1)
        # Use available trials at each time; retain breaks if every trial is missing.
        aggregate[column] = (values.mean(axis=1, skipna=available_only).to_numpy(),
                             values.std(axis=1, ddof=0, skipna=available_only).to_numpy())
    return grid.to_numpy() * step, aggregate


def plot_statistics_table(data, output, title):
    """Save a zoomable table with rounded values; keep full precision in CSV."""
    display = data.copy()
    for column in display.select_dtypes(include='number'):
        if pd.api.types.is_float_dtype(display[column]):
            display[column] = display[column].map(lambda value: f'{value:.3f}')
    display = display.fillna('').astype(str)
    weights = [min(28, max(len(column), *(len(value) for value in display[column]))) + 2
               for column in display]
    fig, axis = plt.subplots(figsize=(max(15, sum(weights) * 0.12),
                                     max(2, len(display) * 0.29 + 1.2)))
    axis.axis('off')
    table = axis.table(cellText=display.values, colLabels=display.columns,
                       colWidths=[weight / sum(weights) for weight in weights],
                       cellLoc='right', bbox=[0, 0, 1, 0.96])
    table.auto_set_font_size(False)
    table.set_fontsize(8)
    for (row, _), cell in table.get_celld().items():
        cell.set_edgecolor('#d4dbe3')
        cell.set_linewidth(0.4)
        cell.set_facecolor('#dce7f4' if row == 0 else '#f3f6fa' if row % 2 == 0 else 'white')
        if row == 0:
            cell.get_text().set_weight('bold')
    fig.suptitle(title, fontsize=13)
    with plt.rc_context({'svg.fonttype': 'none'}):
        fig.savefig(output, bbox_inches='tight')
    plt.close(fig)


def aggregate_group_errors(directories, filename, origin, max_points=2000, available_only=False):
    """Interpolate errors over shared coverage or all trials without extrapolation."""
    frames = [pd.read_csv(Path(directory) / filename) for directory in directories]
    columns = [column for column in frames[0]
               if column.endswith('_error') or column.endswith('_error_norm')]
    times = [frame['timestamp'].to_numpy(dtype=float) - origin for frame in frames]
    start = (min if available_only else max)(time[0] for time in times)
    end = (max if available_only else min)(time[-1] for time in times)
    if end <= start:
        raise ValueError(f'No common time interval for {filename}')
    step = np.median([np.median(np.diff(time)) for time in times])
    count = min(max_points, max(2, int((end - start) / step) + 1))
    grid = np.linspace(start, end, count)
    aggregate = {}
    for column in columns:
        values = np.vstack([np.interp(grid, time, frame[column].to_numpy(dtype=float), left=np.nan, right=np.nan)
                            for time, frame in zip(times, frames)])
        values = pd.DataFrame(values)
        aggregate[column] = (values.mean(axis=0, skipna=available_only).to_numpy(),
                             values.std(axis=0, ddof=0, skipna=available_only).to_numpy())
    return grid, aggregate


def load_group_timeseries(output):
    """Aggregate saved trial errors for HTML and static comparison plots."""
    output = Path(output)
    metadata = json.loads((output / 'comparison_metadata.json').read_text())
    sources = metadata['inputs']
    series = {'pose': [], 'motion': []}
    if metadata.get('rpe_coverage'):
        series['rpe'] = []
        common_indices = (None if metadata.get('comparison_mode') == 'per_trial' else
                          pd.read_csv(output / 'rpe_common_pairs.csv').grid_index.to_numpy())
    for group in dict.fromkeys(source['group'] for source in sources):
        directories = [Path(source['directory']) for source in sources if source['group'] == group]
        origin = json.loads((directories[0] / 'metadata.json').read_text())['gt_start_s']
        for kind in series:
            if kind == 'rpe':
                grid, aggregate = aggregate_rpe_errors(
                    directories, common_indices, metadata['rpe_coverage']['step_sec'])
            elif kind == 'pose' and metadata.get('ape_coverage'):
                files = [output / source['ape_pose_csv'] for source in sources if source['group'] == group]
                grid, aggregate = aggregate_ape_errors(files, metadata['ape_coverage']['step_sec'],
                                                       metadata.get('comparison_mode') == 'per_trial')
            else:
                grid, aggregate = aggregate_group_errors(
                    directories, f'{kind}_errors.csv', origin,
                    available_only=metadata.get('comparison_mode') == 'per_trial')
            series[kind].append((group, grid, aggregate))
    return series


def plot_group_timeseries(output):
    """Plot per-group mean error and one standard deviation from saved trials."""
    series = load_group_timeseries(output)
    metadata = json.loads((output / 'comparison_metadata.json').read_text())
    sources = metadata['inputs']
    for kind, entries in series.items():
        for index, (group, grid, aggregate) in enumerate(entries, 1):
            directories = [Path(source['directory']) for source in sources if source['group'] == group]
            units = pd.read_csv(directories[0] / 'statistics.csv').set_index('metric')['unit']
            slug = re.sub(r'[^a-zA-Z0-9_-]+', '_', str(group)).strip('_') or 'group'
            fig, axes = plt.subplots(len(aggregate), 1, figsize=(12, 2.5 * len(aggregate)),
                                     sharex=True)
            for axis, (metric, (mean, std)) in zip(axes, aggregate.items()):
                axis.plot(grid, mean, color='#1769aa', label='Mean',
                          marker='.' if kind == 'rpe' or len(grid) == 1 else None)
                axis.fill_between(grid, mean - std, mean + std, color='#1769aa',
                                  alpha=0.22, label='±1 SD')
                axis.set_title(metric)
                axis.set_ylabel(units[metric])
                axis.grid(True, alpha=0.3)
            axes[0].legend()
            axes[-1].set_xlabel('Time from GT start [s]')
            detail = f", delta={metadata['rpe_coverage']['delta_sec']} s" if kind == 'rpe' else ''
            if kind == 'rpe' and metadata['rpe_coverage'].get('component_frame'):
                detail += ', components: GT body at interval end'
            if kind == 'pose' and metadata.get('ape_coverage'):
                detail = f", APE step={metadata['ape_coverage']['step_sec']} s"
            fig.suptitle(f'{group}: {kind} errors (n={len(directories)}{detail})')
            fig.tight_layout(rect=[0, 0, 1, 0.985])
            with plt.rc_context({'svg.fonttype': 'none'}):
                fig.savefig(output / f'group_timeseries_{index:02d}_{slug}_{kind}.svg')
            plt.close(fig)
    return series


def plot_group_mean_comparison(series, output):
    """Compare group means over the time interval covered by every group."""
    metadata = json.loads((output / 'comparison_metadata.json').read_text())
    metrics = {
        'pose': [('position_error_norm', 'm'),
                 *((f'position_{axis}_error', 'm') for axis in 'xyz'),
                 ('attitude_angle_error', 'deg')],
        'motion': [('velocity_error_norm', 'm/s'),
                   *((f'velocity_{axis}_error', 'm/s') for axis in 'xyz'),
                   ('angular_velocity_error_norm', 'deg/s'),
                   *((f'angular_velocity_{axis}_error', 'deg/s') for axis in 'xyz')],
    }
    if 'rpe' in series:
        metrics['rpe'] = [(name, RPE_UNITS[name]) for name in series['rpe'][0][2]]
    group_colors = {group: plt.get_cmap('tab20')(index % 20)
                    for index, (group, _, _) in enumerate(series['pose'])}
    for kind, selected in metrics.items():
        fixed_grid = kind == 'rpe' or (kind == 'pose' and metadata.get('ape_coverage'))
        groups = series[kind]
        start = max(grid[0] for _, grid, _ in groups)
        end = min(grid[-1] for _, grid, _ in groups)
        if end <= start and not fixed_grid:
            raise ValueError(f'No common time interval across groups for {kind} errors')
        count = min(2000, max(len(grid) for _, grid, _ in groups))
        grid = np.linspace(start, end, count)
        rows = (len(selected) + 1) // 2
        fig, axes = plt.subplots(rows, 2, figsize=(16, 3 * rows + 1.5), sharex=True)
        for axis, (metric, unit) in zip(axes.flat, selected):
            for group, group_grid, aggregate in groups:
                mean, _ = aggregate[metric]
                x, y = ((group_grid, mean) if fixed_grid
                        else (grid, np.interp(grid, group_grid, mean)))
                axis.plot(x, y, label=group, color=group_colors[group], linewidth=1.4,
                          marker='.' if fixed_grid else None)
            axis.set_title(metric)
            axis.set_ylabel(unit)
            axis.grid(True, alpha=0.3)
        for axis in list(axes.flat)[len(selected):]:
            axis.set_visible(False)
        for axis in axes[-1]:
            if axis.get_visible():
                axis.set_xlabel('Time from GT start [s]')
        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(0.5, 0.97),
                   ncol=min(4, len(groups)), fontsize=8)
        detail = ''
        if kind == 'rpe':
            detail = f" (delta={metadata['rpe_coverage']['delta_sec']} s)"
            if metadata['rpe_coverage'].get('component_frame'):
                detail += '\nComponents: GT body at interval end'
        elif kind == 'pose' and metadata.get('ape_coverage'):
            detail = f" (APE step={metadata['ape_coverage']['step_sec']} s)"
        fig.suptitle(f'Group mean {kind} errors{detail}', y=1.02)
        fig.tight_layout(rect=[0, 0, 1, 0.88])
        with plt.rc_context({'svg.fonttype': 'none'}):
            fig.savefig(output / f'comparison_timeseries_{kind}.svg', bbox_inches='tight')
        plt.close(fig)


def plot_errors(pose, motion, statistics, output, origin):
    output.mkdir(parents=True)
    plot_statistics_table(statistics, output / 'statistics.svg', 'Trial statistics')
    ape_metadata = None
    if 'grid_index' in pose:
        ape_metadata = json.loads((output.parent / 'metadata.json').read_text())['ape']
        pose = time_grid_plot_frame(pose, ape_metadata['step_sec'], origin)
    datasets = [('pose', pose), ('motion', motion)]
    rpe_path = output.parent / 'rpe_errors.csv'
    if rpe_path.is_file():
        metadata = json.loads((output.parent / 'metadata.json').read_text())['rpe']
        datasets.append(('rpe', time_grid_plot_frame(pd.read_csv(rpe_path), metadata['step_sec'], origin)))
    for name, data in datasets:
        columns = [c for c in data if c.endswith('_error') or c.endswith('_error_norm')]
        fig, axes = plt.subplots(len(columns), 1, figsize=(12, 2.5 * len(columns)), sharex=True)
        for axis, column in zip(axes, columns):
            row = statistics.set_index('metric').loc[column]
            axis.plot(data.timestamp - origin, data[column],
                      marker='.' if name == 'rpe' or len(data) == 1 else None)
            axis.set_ylabel(row['unit'])
            axis.set_title(f'{column} ({row["frame"]})')
            axis.grid(True)
        axes[-1].set_xlabel('Time from GT start [s]')
        if name == 'rpe':
            fig.suptitle(f"RPE (delta={metadata['delta_sec']} s)")
        elif name == 'pose' and ape_metadata is not None:
            fig.suptitle(f"APE (step={ape_metadata['step_sec']} s)")
        fig.tight_layout()
        fig.savefig(output / f'{name}_errors.svg')
        plt.close(fig)
    for name, columns, unit in [('position', [f'position_{a}' for a in 'xyz'], 'm'),
                                 ('attitude', ['roll', 'pitch', 'yaw'], 'deg')]:
        fig, axes = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
        for axis, column in zip(axes, columns):
            for label in ('est', 'gt'):
                axis.plot(pose.timestamp - origin, pose[f'{column}_{label}'], label=label)
            axis.set_ylabel(f'{column} [{unit}]')
            axis.grid(True)
            axis.legend()
        axes[-1].set_xlabel('Time from GT start [s]')
        fig.tight_layout()
        fig.savefig(output / f'{name}.svg')
        plt.close(fig)
    for name in ('velocity', 'angular_velocity'):
        fig, axes = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
        for axis, component in zip(axes, 'xyz'):
            for label in ('est', 'gt'):
                axis.plot(motion.timestamp - origin, motion[f'{name}_{component}_{label}_world'], label=label)
            axis.set_ylabel(f'{component} [{"m/s" if name == "velocity" else "deg/s"}]')
            axis.grid(True)
            axis.legend()
        axes[0].set_title(f'{name} in world')
        axes[-1].set_xlabel('Time from GT start [s]')
        fig.tight_layout()
        fig.savefig(output / f'{name}.svg')
        plt.close(fig)
    fig = plt.figure(figsize=(8, 6))
    axis = fig.add_subplot(111, projection='3d')
    for label in ('est', 'gt'):
        axis.plot(*(pose[f'position_{a}_{label}'] for a in 'xyz'), label=label)
    axis.set(xlabel='X [m]', ylabel='Y [m]', zlabel='Z [m]')
    axis.legend()
    fig.savefig(output / 'trajectory.svg')
    plt.close(fig)


def plot_comparison(trials, output, groups=None):
    metrics = list(trials.metric.unique())
    fig, axes = plt.subplots(len(metrics), 1, figsize=(12, 3 * len(metrics)), squeeze=False)
    for axis, metric in zip(axes[:, 0], metrics):
        values = trials[trials.metric == metric]
        axis.bar(values['label'], values.rmse)
        axis.set_title(metric)
        axis.set_ylabel(f'RMSE [{values.unit.iloc[0]}]')
        axis.tick_params(axis='x', labelrotation=30)
    fig.tight_layout()
    fig.savefig(output / 'comparison.svg')
    plt.close(fig)
    if groups is None:
        groups = pd.read_csv(output / 'group_statistics.csv')
    plot_statistics_table(groups, output / 'group_statistics.svg', 'Group statistics')
    for index, (name, rows) in enumerate(trials.groupby('group', sort=False), 1):
        slug = re.sub(r'[^a-zA-Z0-9_-]+', '_', str(name)).strip('_') or 'group'
        plot_statistics_table(rows, output / f'trial_statistics_{index:02d}_{slug}.svg',
                              f'Trial statistics: {name}')
    series = plot_group_timeseries(output)
    plot_group_mean_comparison(series, output)
    from .viewer import write_comparison_viewer
    write_comparison_viewer(series, output)
