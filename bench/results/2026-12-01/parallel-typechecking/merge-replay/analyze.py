#!/usr/bin/env python3
"""Verify the cold and proof arms and summarize paired merge timings."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def merge_trace(report):
    """Read three ordered joins from each traced pipeline compile."""
    with gzip.open(report.with_suffix('.log.gz'), 'rt') as source:
        runs = {}
        values = None
        for line in source:
            words = line.split()
            if not words:
                continue
            if words[0] == 'RUN':
                key = (words[1], int(words[4]))
                assert key not in runs
                values = runs[key] = {'phases': defaultdict(list), 'ownership': [], 'worker_sort': [],
                                      'encoded_ready': []}
            elif words[0] == 'LIVE_MERGE_PART':
                values['phases'][words[2]].append(int(words[-1]))
            elif words[0] == 'NATIVE_OWNERSHIP':
                values['ownership'].append(list(map(int, words[-4:])))
            elif words[0] == 'LIVE_JOIN_PUBLISH':
                values['worker_sort'].append(int(words[-1]))
            elif words[0] == 'NATIVE_PACKET':
                values['encoded_ready'].append(int(words[-1]))
    return runs


def join_metrics(entry):
    phases = entry['phases']
    assert len(phases['close']) == len(entry['ownership']) == len(entry['encoded_ready']) == 3
    assert len(entry['worker_sort']) in (0, 3)
    return {
        'total': sum(sum(intervals) for intervals in phases.values()),
        'ownership': sum(phases['ownership']),
        'matching': sum(times[0] for times in entry['ownership']),
        'maps': sum(times[1] for times in entry['ownership']),
        'node_plan': sum(phases['node_apply']),
        'syntax_main': sum(phases['syntax']),
        'apply_wait': sum(phases['join_concurrent']),
        'worker_sort': sum(entry['worker_sort']),
        'encoded_ready_delta_at_prepare_demand': entry['encoded_ready'][2],
    }


def timings(rows, estimate, trace=None):
    rows_by_arm = defaultdict(dict)
    for row in rows:
        arm, index = row['arm'], row['round']
        assert row['kind'] == 'wasm' and row['jobs'] == 8
        assert index >= 0 and index not in rows_by_arm[arm]
        rows_by_arm[arm][index] = row
    baselines = ('ordinary', 'install-replay')
    expected_indices = rows_by_arm['ordinary'].keys()
    assert expected_indices and all(series.keys() == expected_indices for series in rows_by_arm.values())
    result = {}
    for arm, series in rows_by_arm.items():
        row_summary = {
            'wall_ms': median(row['wall_ns'] for row in series.values()) / 1e6,
            'cpu_pressure_ms': median(row['cpu_pressure_us'] for row in series.values()) / 1e3,
            'wall_vs': {base: estimate([row['wall_ns'] - rows_by_arm[base][i]['wall_ns']
                                      for i, row in series.items()]) for base in baselines if arm != base},
            'replays': [sum('installed' in body for body in row['bodies'].values())
                        for row in series.values()],
        }
        if trace and arm != 'ordinary':
            samples = {i: join_metrics(trace[(arm, i)]) for i in series}
            reference = {i: join_metrics(trace[('install-replay', i)]) for i in series}
            row_summary['join_ms'] = {key: median(sample[key] for sample in samples.values()) / 1e6
                                      for key in next(iter(samples.values()))}
            if arm != 'install-replay':
                row_summary['join_vs_replay'] = {
                    key: estimate([sample[key] - reference[i][key] for i, sample in samples.items()])
                    for key in row_summary['join_ms']
                }
        result[arm] = row_summary
    return result


def proof(rows):
    by_arm = defaultdict(dict)
    for row in rows:
        arm = row['arm']
        key = f'{row["jobs"]}-{row["kind"]}'
        assert row['round'] == -1 and key not in by_arm[arm]
        by_arm[arm][key] = sorted(fn for fn, body in row['bodies'].items() if 'installed' in body)
    expected = {f'{jobs}-{kind}' for jobs in (1, 4, 8) for kind in ('ir', 'wasm')}
    assert all(series.keys() == expected for series in by_arm.values())
    return dict(outputs=len(rows), replays=dict(by_arm))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('replay_evaluator', type=Path)
    parser.add_argument('mode', choices=('profile', 'cold', 'proof'))
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    evaluator = runpy.run_path(str(args.replay_evaluator))
    rows = evaluator['runs'](args.report)
    if args.mode == 'proof':
        result = proof(rows)
    else:
        trace = merge_trace(args.report) if args.mode == 'profile' else None
        result = timings(rows, evaluator['estimate'], trace)
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
