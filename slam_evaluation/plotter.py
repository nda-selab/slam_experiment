"""Render saved evaluation tables without recalculating metrics."""
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd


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


def plot_errors(pose, motion, statistics, output, origin):
    output.mkdir(parents=True)
    plot_statistics_table(statistics, output / 'statistics.svg', 'Trial statistics')
    for name, data in [('pose', pose), ('motion', motion)]:
        columns = [c for c in data if c.endswith('_error') or c.endswith('_error_norm')]
        fig, axes = plt.subplots(len(columns), 1, figsize=(12, 2.5 * len(columns)), sharex=True)
        for axis, column in zip(axes, columns):
            row = statistics.set_index('metric').loc[column]
            axis.plot(data.timestamp - origin, data[column])
            axis.set_ylabel(row['unit'])
            axis.set_title(f'{column} ({row["frame"]})')
            axis.grid(True)
        axes[-1].set_xlabel('Time from GT start [s]')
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
