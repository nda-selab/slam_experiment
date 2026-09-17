"""Render saved evaluation tables without recalculating metrics."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def plot_errors(pose, motion, statistics, output, origin):
    output.mkdir(parents=True)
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


def plot_comparison(trials, output):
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
