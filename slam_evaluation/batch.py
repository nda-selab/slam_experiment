"""Evaluate a YAML trial list with shared settings and compare the results."""
from pathlib import Path

import yaml

from .comparison import compare
from .evaluator import evaluate, load_settings


def load_batch(path):
    path = Path(path).expanduser().resolve()
    document = yaml.safe_load(path.read_text())
    required = {'evaluation_config', 'output_dir', 'trials'}
    if not isinstance(document, dict) or set(document) != required:
        raise ValueError('Batch YAML requires exactly evaluation_config, output_dir and trials')

    def resolve(value, field):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'{field} must be a non-empty path string')
        return (path.parent / Path(value).expanduser()).resolve()

    settings_path = resolve(document['evaluation_config'], 'evaluation_config')
    settings = load_settings(settings_path)
    if not settings['gt_csv'] or not Path(settings['gt_csv']).is_file():
        raise ValueError('evaluation_config must specify an existing gt_csv')
    output = resolve(document['output_dir'], 'output_dir')
    if output.exists():
        raise ValueError(f'Output directory already exists: {output}')
    supplied = document['trials']
    if not isinstance(supplied, list) or not supplied:
        raise ValueError('trials must be a non-empty list')
    trials, labels = [], set()
    for index, trial in enumerate(supplied, 1):
        if not isinstance(trial, dict) or set(trial) != {'label', 'group', 'csv'}:
            raise ValueError(f'Trial {index} requires exactly label, group and csv')
        label, group = trial['label'], trial['group']
        if (not isinstance(label, str) or not label.strip() or label in ('.', '..')
                or '/' in label or '\\' in label):
            raise ValueError(f'Trial {index}: label must be a non-empty directory name')
        if label in labels:
            raise ValueError(f'Duplicate trial label: {label}')
        if not isinstance(group, str) or not group.strip():
            raise ValueError(f'Trial {index}: group must be a non-empty string')
        csv = resolve(trial['csv'], f'Trial {label} csv')
        if not csv.is_file():
            raise ValueError(f'Trial {label}: CSV does not exist: {csv}')
        labels.add(label)
        trials.append(dict(label=label, group=group, csv=str(csv)))
    return settings, output, trials


def evaluate_batch(path, plot=False):
    settings, output, trials = load_batch(path)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'evaluation_settings.yaml').write_text(yaml.safe_dump(settings, sort_keys=False))
    (output / 'batch_config.yaml').write_text(yaml.safe_dump(dict(
        evaluation_config='evaluation_settings.yaml',
        output_dir=str(output), trials=trials), sort_keys=False))
    directories = []
    for trial in trials:
        directory = output / 'trials' / trial['label']
        try:
            pose, motion, statistics, metadata = evaluate(trial['csv'], directory, settings)
            if plot:
                from .plotter import plot_errors
                plot_errors(pose, motion, statistics, directory / 'plots', metadata['gt_start_s'])
        except (ValueError, OSError, KeyError) as error:
            raise ValueError(f"Trial {trial['label']}: {error}") from error
        directories.append(directory)
    if len(directories) > 1:
        table, _ = compare(directories, output / 'comparison',
                           [trial['label'] for trial in trials],
                           [trial['group'] for trial in trials])
        if plot:
            from .plotter import plot_comparison
            plot_comparison(table, output / 'comparison')
    return output
