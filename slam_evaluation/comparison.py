"""Compare compatible saved evaluations; preserve trial and group statistics."""
import json
from pathlib import Path

import pandas as pd
import numpy as np
import yaml

from .ape import evaluate_ape_samples
from .runtime import read_runtime, summarize_runtime_groups
from .statistics import summarize, summarize_rpe

MIN_COMMON_INTERVAL_FRACTION = 0.98


def common_grid_indices(frames, kind, minimum):
    common = union = frames[0].index
    for frame in frames[1:]:
        common = common.intersection(frame.index)
        union = union.union(frame.index)
    common = common.sort_values()
    fraction = len(common) / len(union) if len(union) else 0.0
    if minimum is not None and (not len(common) or fraction < minimum):
        raise ValueError(f'Incompatible valid {kind}: common coverage {fraction:.1%} '
                         f'is below {minimum:.1%}')
    return common, union, fraction


def replace_statistics(table, statistics):
    for _, row in statistics.iterrows():
        mask = table.metric == row.metric
        for column in statistics.columns:
            if column != 'metric':
                table.loc[mask, column] = row[column]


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
            min_common_interval_fraction=MIN_COMMON_INTERVAL_FRACTION,
            comparison_mode="common"):
    if comparison_mode not in ("common", "per_trial"):
        raise ValueError("comparison_mode must be common or per_trial")
    independent = comparison_mode == "per_trial"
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
    rpe_frames, ape_frames = [], []
    runtime_rows = []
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
        runtime_rows.append(dict(label=label, group=group,
                                 **read_runtime(directory / 'runtime_statistics.csv')))
        if 'rpe' in metadata:
            rpe_frames.append(pd.read_csv(directory / 'rpe_errors.csv').set_index('grid_index'))
            rpe_definition = metadata['rpe']
        if 'ape' in metadata:
            ape_frames.append(pd.read_csv(directory / 'ape_samples.csv').set_index('grid_index'))
            ape_origin = metadata['ape']['grid_origin_s']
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
    common_fraction = (max(0.0, common_end - common_start) / (union_end - union_start)
                       if union_end > union_start else 1.0)
    if not independent and common_fraction < min_common_interval_fraction:
        raise ValueError(f'Incompatible actual evaluation intervals: common coverage '
                         f'{common_fraction:.1%} is below {min_common_interval_fraction:.1%}')
    rpe_coverage = None
    if rpe_frames:
        if len(rpe_frames) != len(tables):
            raise ValueError('Incompatible RPE metadata across evaluation directories')
        common, union, fraction = common_grid_indices(
            rpe_frames, 'RPE pairs', None if independent else min_common_interval_fraction)
        # Compare identical time windows even when trial endpoints or gaps differ.
        for table, frame in zip(tables, rpe_frames):
            if not independent:
                replace_statistics(table, summarize_rpe(frame.loc[common]))
        rpe_coverage = dict(common_pair_count=len(common), union_pair_count=len(union),
                            common_fraction=fraction,
                            minimum_common_fraction=None if independent else min_common_interval_fraction,
                            trial_valid_pair_counts=[len(frame) for frame in rpe_frames],
                            statistics_scope='per_trial' if independent else 'common_valid_pairs',
                            delta_sec=reference['rpe_delta_sec'],
                            step_sec=reference['rpe_step_sec'],
                            max_gap_sec=reference['rpe_max_gap_sec'],
                            component_frame=rpe_definition.get('component_frame'),
                            rotation_representation=rpe_definition.get('rotation_representation'))
    ape_coverage, ape_poses = None, []
    if ape_frames:
        if len(ape_frames) != len(tables):
            raise ValueError('Incompatible APE metadata across evaluation directories')
        ape_common, ape_union, fraction = common_grid_indices(
            ape_frames, 'APE samples', None if independent else min_common_interval_fraction)
        for index, (table, frame, source) in enumerate(zip(tables, ape_frames, sources), 1):
            try:
                if independent:
                    pose = pd.read_csv(Path(source['directory']) / 'pose_errors.csv')
                    saved = json.loads((Path(source['directory']) / 'metadata.json').read_text())
                    transform = saved['alignment_transform']
                else:
                    pose, transform = evaluate_ape_samples(frame.loc[ape_common].reset_index(), reference)
            except ValueError as error:
                raise ValueError(f"APE comparison for {source['label']}: {error}") from error
            if not independent:
                replace_statistics(table, summarize(pose, pd.DataFrame(), reference))
            source['ape_pose_csv'] = f'ape_pose_errors/{index:04d}.csv'
            source['ape_alignment_transform'] = transform
            ape_poses.append(pose)
        # Break every group's plot at any source gap, including gaps narrower
        # than the chosen grid step whose endpoints themselves remain valid.
        if not independent:
            breaks = np.logical_or.reduce([np.diff(pose.segment_id.to_numpy()) != 0 for pose in ape_poses])
            common_segments = np.r_[0, np.cumsum(breaks)]
            for pose in ape_poses:
                pose['segment_id'] = common_segments
        ape_coverage = dict(common_point_count=len(ape_common), union_point_count=len(ape_union),
                            common_fraction=fraction,
                            minimum_common_fraction=None if independent else min_common_interval_fraction,
                            trial_valid_point_counts=[len(frame) for frame in ape_frames],
                            statistics_scope='per_trial' if independent else 'common_valid_times_with_refitted_alignment',
                            grid_origin_s=ape_origin, step_sec=reference['ape_step_sec'],
                            max_gap_sec=reference['ape_max_gap_sec'], alignment=reference['alignment'],
                            alignment_reference_s=(float(ape_poses[0].timestamp.iloc[0])
                                                   if not independent and reference['alignment'] == 'initial' else None))
    trials = pd.concat(tables, ignore_index=True)
    # Every trial has equal weight; sample counts are not pooled.
    summary = summarize_groups(trials)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    trials.to_csv(output / 'trial_statistics.csv', index=False)
    summary.to_csv(output / 'group_statistics.csv', index=False)
    runtime_trials = pd.DataFrame(runtime_rows)
    runtime_trials.to_csv(output / 'trial_runtime_statistics.csv', index=False)
    summarize_runtime_groups(runtime_trials).to_csv(output / 'group_runtime_statistics.csv', index=False)
    if rpe_coverage is not None and not independent:
        pd.DataFrame({'grid_index': common}).to_csv(output / 'rpe_common_pairs.csv', index=False)
    if ape_coverage is not None:
        if not independent:
            pd.DataFrame({'grid_index': ape_common}).to_csv(output / 'ape_common_times.csv', index=False)
        (output / 'ape_pose_errors').mkdir()
        for source, pose in zip(sources, ape_poses):
            pose.to_csv(output / source['ape_pose_csv'], index=False)
    interval_coverage = dict(common_start_s=common_start, common_end_s=common_end,
                             union_start_s=union_start, union_end_s=union_end,
                             common_fraction=common_fraction,
                             minimum_common_fraction=None if independent else min_common_interval_fraction)
    (output / 'comparison_metadata.json').write_text(json.dumps(dict(
        comparison_mode=comparison_mode, inputs=sources, compatibility=reference, interval_coverage=interval_coverage,
        rpe_coverage=rpe_coverage, ape_coverage=ape_coverage,
        runtime_scope='whole_trial'), indent=2) + '\n')
    return trials, summary
