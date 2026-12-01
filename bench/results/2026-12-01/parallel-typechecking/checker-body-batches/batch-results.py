#!/usr/bin/env python3
"""Compare direct worker checking and ordered demand in the same compiler run."""
import gzip
import json
from pathlib import Path
import sys


result_columns = ('specializations', 'types', 'effects', 'nodes', 'symbols',
                  'diagnostics', 'warnings')


def summarize(run):
    ordered, worker = run.pop('bodies')
    checks = []
    for fn, first in ordered.items():
        if fn not in worker:
            checks.append(dict(fn=fn, status='missing'))
            continue
        second = worker[fn]
        start, end, *ordered_counts, ordered_caller, ordered_type, ordered_flags = first
        began, finished, *worker_counts, worker_caller, worker_type, worker_flags = second
        differences = {name: [a, b] for name, a, b in zip(result_columns, ordered_counts, worker_counts) if a != b}
        if ordered_type != worker_type:
            differences['function_type'] = [ordered_type, worker_type]
        if ordered_flags != worker_flags:
            differences['function_flags'] = [ordered_flags, worker_flags]
        checks.append(dict(fn=fn, status='different' if differences else 'same_counts',
                           ordered_ns=end-start, worker_ns=finished-began, ready_ns=start-finished,
                           ordered_caller=ordered_caller, worker_caller=worker_caller,
                           differences=differences))
    stable = [item for item in checks if item['status'] == 'same_counts']
    early = [item for item in stable if item['ready_ns'] >= 0]
    return dict(**run, checks=checks, same_counts=len(stable), ready=len(early),
                ordered_ns=sum(item.get('ordered_ns', 0) for item in checks),
                ready_ordered_ns=sum(item['ordered_ns'] for item in early))


def read_runs(path):
    rows = []
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            if line.startswith('RUN '):
                _, arm, round_index = line.split()
                rows.append(dict(arm=arm, round=int(round_index), bodies=[{}, {}]))
            elif line.startswith('LIVE_ENGINE_LANE_BATCH '):
                side, fn, *sample = map(int, line.split()[1:])
                assert fn not in rows[-1]['bodies'][side]
                rows[-1]['bodies'][side][fn] = sample
            elif line.startswith('LIVE_ENGINE_LANE_EXIT '):
                rows[-1]['worker_exit'] = list(map(int, line.split()[1:]))
            elif line.startswith('LIVE_ENGINE_LANE_TAPE 1 '):
                values = list(map(int, line.split()[2:]))
                start, end = values[:2]
                rows[-1]['worker_ns'] = end-start if start else None
                rows[-1]['worker_diagnostics'] = values[5]
                rows[-1]['worker_warnings'] = values[6]
    return [summarize(row) for row in rows if row['bodies'][1]]


print(json.dumps({path.stem.split('.')[0]: read_runs(path) for path in map(Path, sys.argv[1:])}, indent=2))
