#!/usr/bin/env python3
"""Summarize live root waits and certification from matched runs."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import statistics

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('runs', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
run_data = json.loads(args.runs.read_text())
events = {}
with gzip.open(args.runs.with_suffix('.log.gz'), 'rt') as raw:
    for line in raw:
        fields = line.split()
        if fields[:1] == ['RUN']:
            _, arm, jobs, kind, index = fields
            row = events[arm, int(jobs), kind, int(index)] = dict(init=[], certified=[])
        elif fields[:1] == ['LIVE_ROOT_INPUT_RECEIVE']:
            row['init'].append(int(fields[1]))
        elif fields[:1] == ['LIVE_PREP_INPUT_WAIT']:
            row[fields[1]] = int(fields[4]) - int(fields[2])
        elif fields[:1] == ['LIVE_EARLY_ROOT_OFFER']:
            launch, start, finish, count = map(int, fields[1:])
            assert count == 4
            row.update(producer_start=start - launch, producer_check=finish - start, producer_done=finish)
        elif fields[:1] == ['LIVE_ROOT_INPUT_SEND']:
            row['ordered_done'] = int(fields[1])
        elif fields[:1] == ['LIVE_EARLY_ROOT_CERTIFIED']:
            target, count, pending = map(int, fields[1:])
            assert count == 4
            row['certified'].append((target, pending))

phases = defaultdict(list)
proofs = []
for run in run_data['rows']:
    expected = run_data['expected']
    assert run['returncode'] == 0 and run['output'] == expected[run['kind']], run
    assert run['warnings'] == expected['warnings'], run
    arm, jobs, index = run['arm'], run['jobs'], run['round']
    if arm == 'ordinary':
        continue
    row = events[arm, jobs, run['kind'], index]
    assert run['success'] and len(run['checkpoints']) == 3, run
    if arm == 'install-early-root':
        assert sorted(target for target, _ in row['certified']) == [1028544, 1037136], row
    assert len(row['init']) == 2, row
    if index < 0:
        proofs.append(dict(arm=arm, jobs=jobs, kind=run['kind'], certified=row['certified']))
        continue
    row['slowest_init'] = max(row['init'])
    row['complete_ready'] = run['packets'][1][-1]
    row['prepare_ready'] = run['packets'][2][-1]
    row['pressure_permille'] = run['cpu_pressure_us'] * 1_000_000 / run['wall_ns']
    if 'producer_done' in row:
        row['producer_lead'] = row['ordered_done'] - row['producer_done']
    phases[arm].append(row)

summary = {}
for arm, rows in phases.items():
    summary[arm] = {
        f'{field}_ms': round(statistics.median(row[field] for row in rows) / 1e6, 3)
        for field in ('slowest_init', 'copy', 'prefix', 'complete_ready', 'prepare_ready',
                      'producer_start', 'producer_check', 'producer_lead')
        if field in rows[0]
    }
    summary[arm]['cpu_pressure_permille'] = round(statistics.median(row['pressure_permille'] for row in rows), 1)
args.output.write_text(json.dumps(dict(medians=summary, proof=proofs), indent=2) + '\n')
