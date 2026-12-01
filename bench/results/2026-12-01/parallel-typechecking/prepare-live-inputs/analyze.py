#!/usr/bin/env python3
"""Summarize paired Blot2 wall time, input waits and final packet deadlines."""
import argparse
import gzip
import json
from pathlib import Path
import random
import statistics

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('runs', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
data = json.loads(args.runs.read_text())
trace = {}
with gzip.open(args.runs.with_suffix('.log.gz'), 'rt') as raw:
    for line in raw:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == 'RUN':
            mode, jobs, kind, index = fields[1:]
            key = (mode, int(jobs), kind, int(index))
            trace[key] = dict(waits={})
        elif fields[0] == 'LIVE_PREP_INPUT_WAIT':
            demand, published, arrived = map(int, fields[2:])
            trace[key]['waits'][fields[1]] = {
                'late_ns': published - demand,
                'elapsed_ns': arrived - demand,
            }
        elif fields[0] == 'LIVE_PREP_PREFIX_RESERVE':
            trace[key]['reserve_ns'] = int(fields[-1])
        elif fields[0] == 'LIVE_PREP_PREFIX_FIRST_USE':
            trace[key]['first_body'] = int(fields[1])
        elif fields[0] == 'LIVE_PREP_INPUT_SPAN':
            worker, donor, copy, prefix = map(int, fields[1:])
            trace[key]['donor_offset_ns'] = donor - worker
            trace[key]['copy_done_ns'] = copy - donor
            trace[key]['prefix_done_ns'] = prefix - donor

rows = {}
for row in data['rows']:
    key = row['arm'], row['jobs'], row['kind'], row['round']
    rows[key] = row | trace[key]
    if row['packets']:
        rows[key]['prepare_packet_late_ns'] = row['packets'][-1][-1]

rng = random.Random(20261201)


def ms(ns):
    return round(ns / 1e6, 3)


def paired(first, second, count, field):
    changes = [second[index][field] - first[index][field] for index in range(count)]
    bootstrapped = sorted(statistics.median(rng.choices(changes, k=count)) for _ in range(10000))
    return dict(paired_ms=ms(statistics.median(changes)),
                wins=sum(change < 0 for change in changes),
                resampled_median_ms=[ms(bootstrapped[250]), ms(bootstrapped[9750])])


modes = {mode: {} for mode, _, _, _ in rows}
for (mode, _, _, index), row in rows.items():
    if index >= 0:
        assert row['success'], row
        modes[mode][index] = row
count = len(modes['ordinary'])
summary = {}
for mode, samples in sorted(modes.items()):
    trial = list(samples.values())
    result = dict(wall_ms=ms(statistics.median(row['wall_ns'] for row in trial)))
    if mode != 'ordinary':
        result['versus_ordinary'] = paired(modes['ordinary'], samples, count, 'wall_ns')
        result['versus_frozen_inputs'] = paired(modes['install'], samples, count, 'wall_ns')
        lateness = [row['prepare_packet_late_ns'] for row in trial]
        result['packet_late_ms'] = ms(statistics.median(lateness))
        result['packet_ready'] = sum(ns <= 0 for ns in lateness)
    if mode in ('install-receipt', 'install-deferred'):
        for input_name in ('copy', 'prefix'):
            waits = [row['waits'][input_name] for row in trial]
            result[input_name] = {
                field.removesuffix('_ns') + '_ms': ms(statistics.median(w[field] for w in waits))
                for field in ('late_ns', 'elapsed_ns')
            }
        for field in ('donor_offset_ns', 'copy_done_ns', 'prefix_done_ns'):
            result[field.removesuffix('_ns') + '_ms'] = ms(
                statistics.median(row[field] for row in trial))
        if mode == 'install-deferred':
            result['first_reader_bodies'] = sorted({row['first_body'] for row in trial})
    if mode == 'install-deferred':
        result['versus_eager_receipt'] = paired(modes['install-receipt'], samples, count, 'wall_ns')
    for field in ('pure_check_ns', 'lifetime_ns'):
        if field in trial[0]:
            result[field.removesuffix('_ns') + '_ms'] = ms(statistics.median(row[field] for row in trial))
            result[field.removesuffix('_ns') + '_versus_ordinary'] = paired(
                modes['ordinary'], samples, count, field)
    summary[mode] = result

proof = [row for key, row in rows.items() if key[-1] == -1]
args.output.write_text(json.dumps(dict(
    compiler=data['compiler'], expected=data['expected'], pairs=count,
    summary=summary, proof=[dict(arm=row['arm'], jobs=row['jobs'], kind=row['kind'],
                                success=row['success'], output=row['output'], warnings=row['warnings'])
                            for row in proof]), indent=2) + '\n')
