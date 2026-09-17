"""Evaluate a YAML trial list with sequence settings and compare the results."""
import math
from pathlib import Path

import yaml

from .comparison import MIN_COMMON_INTERVAL_FRACTION, compare
from .evaluator import evaluate, load_settings

TIME_UNITS = {'s', 'ms', 'us', 'ns', 'auto'}


def load_batch(path):
    path = Path(path).expanduser().resolve()
    document = yaml.safe_load(path.read_text())
    required = {'evaluation_config', 'gt_csv', 'estimate_time_unit', 'gt_time_unit',
                'time_min', 'time_max', 'output_dir', 'trials'}
    allowed = required | {'min_common_interval_fraction'}
    if not isinstance(document, dict) or not required <= set(document) or set(document) - allowed:
        raise ValueError('Batch YAML requires exactly evaluation_config, gt_csv, '
                         'estimate_time_unit, gt_time_unit, time_min, time_max, output_dir and trials; '
                         'min_common_interval_fraction is optional')

    def resolve(value, field):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'{field} must be a non-empty path string')
        return (path.parent / Path(value).expanduser()).resolve()

    settings_path = resolve(document['evaluation_config'], 'evaluation_config')
    settings = load_settings(settings_path)
    gt_path = resolve(document['gt_csv'], 'gt_csv')
    if not gt_path.is_file():
        raise ValueError(f'gt_csv does not exist: {gt_path}')
    settings['gt_csv'] = str(gt_path)
    for key in ('estimate_time_unit', 'gt_time_unit'):
        value = document[key]
        if not isinstance(value, str) or value not in TIME_UNITS:
            raise ValueError(f'{key} must be s, ms, us, ns or auto')
        settings[key] = value
    for key in ('time_min', 'time_max'):
        value = document[key]
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not math.isfinite(value)):
            raise ValueError(f'{key} must be a finite number or null')
        settings[key] = value
    if settings['time_min'] is not None and settings['time_max'] is not None:
        if settings['time_min'] >= settings['time_max']:
            raise ValueError('time_min must be smaller than time_max')
    output = resolve(document['output_dir'], 'output_dir')
    if output.exists():
        raise ValueError(f'Output directory already exists: {output}')
    supplied = document['trials']
    if not isinstance(supplied, list) or not supplied:
        raise ValueError('trials must be a non-empty list')
    trials, labels = [], set()
    for index, trial in enumerate(supplied, 1):
        if (not isinstance(trial, dict) or not {'label', 'group', 'csv'} <= set(trial)
                or set(trial) - {'label', 'group', 'csv', 'estimate_time_unit'}):
            raise ValueError(f'Trial {index} requires label, group, csv and optionally estimate_time_unit')
        label, group = trial['label'], trial['group']
        if (not isinstance(label, str) or not label.strip() or label in ('.', '..')
                or '/' in label or '\\' in label):
            raise ValueError(f'Trial {index}: label must be a non-empty directory name')
        if label in labels:
            raise ValueError(f'Duplicate trial label: {label}')
        if not isinstance(group, str) or not group.strip():
            raise ValueError(f'Trial {index}: group must be a non-empty string')
        if ('estimate_time_unit' in trial and
                (not isinstance(trial['estimate_time_unit'], str)
                 or trial['estimate_time_unit'] not in TIME_UNITS)):
            raise ValueError(f'Trial {index}: estimate_time_unit must be s, ms, us, ns or auto')
        csv = resolve(trial['csv'], f'Trial {label} csv')
        if not csv.is_file():
            raise ValueError(f'Trial {label}: CSV does not exist: {csv}')
        labels.add(label)
        resolved_trial = dict(label=label, group=group, csv=str(csv))
        if 'estimate_time_unit' in trial:
            resolved_trial['estimate_time_unit'] = trial['estimate_time_unit']
        trials.append(resolved_trial)
    min_fraction = document.get('min_common_interval_fraction', MIN_COMMON_INTERVAL_FRACTION)
    if (isinstance(min_fraction, bool) or not isinstance(min_fraction, (int, float))
            or not 0 < min_fraction <= 1):
        raise ValueError('min_common_interval_fraction must be greater than 0 and at most 1')
    return settings, output, trials, min_fraction


def evaluate_batch(path, plot=False):
    settings, output, trials, min_fraction = load_batch(path)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'evaluation_settings.yaml').write_text(yaml.safe_dump(settings, sort_keys=False))
    (output / 'batch_config.yaml').write_text(yaml.safe_dump(dict(
        evaluation_config='evaluation_settings.yaml',
        gt_csv=settings['gt_csv'],
        estimate_time_unit=settings['estimate_time_unit'],
        gt_time_unit=settings['gt_time_unit'],
        time_min=settings['time_min'], time_max=settings['time_max'],
        min_common_interval_fraction=min_fraction,
        output_dir=str(output), trials=trials), sort_keys=False))
    directories = []
    for trial in trials:
        directory = output / 'trials' / trial['label']
        try:
            trial_settings = {**settings, 'estimate_time_unit': trial.get(
                'estimate_time_unit', settings['estimate_time_unit'])}
            pose, motion, statistics, metadata = evaluate(trial['csv'], directory, trial_settings)
            if plot:
                from .plotter import plot_errors
                plot_errors(pose, motion, statistics, directory / 'plots', metadata['gt_start_s'])
        except (ValueError, OSError, KeyError) as error:
            raise ValueError(f"Trial {trial['label']}: {error}") from error
        directories.append(directory)
    if len(directories) > 1:
        table, _ = compare(directories, output / 'comparison',
                           [trial['label'] for trial in trials],
                           [trial['group'] for trial in trials], min_fraction)
        if plot:
            from .plotter import plot_comparison
            plot_comparison(table, output / 'comparison')
    return output
