#!/usr/bin/env python3
"""Compare packet deadlines and cold time across matching Blot2 rounds."""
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
if args.runs.suffix == '.gz':
    with gzip.open(args.runs, 'rt') as raw:
        run = json.load(raw)
else:
    run = json.loads(args.runs.read_text())

rounds = {}
proof = []
for row in run['rows']:
    arm, index = row['arm'], row['round']
    if index < 0:
        proof.append(dict(arm=arm, jobs=row['jobs'], kind=row['kind'],
                          all_checks_passed=row['success'], output=row['output'],
                          warnings=row['warnings'], checkpoints=row['checkpoints']))
        continue
    assert row['success'], row
    rounds.setdefault(arm, {})[index] = row

rng = random.Random(20261201)


def ms(ns):
    return round(ns / 1e6, 3)


def paired(first, second, field):
    assert first.keys() == second.keys()
    changes = [second[index][field] - first[index][field] for index in sorted(first)]
    samples = sorted(statistics.median(rng.choices(changes, k=len(changes))) for _ in range(10000))
    return dict(paired_ms=ms(statistics.median(changes)),
                wins=sum(change < 0 for change in changes),
                resampled_median_ms=[ms(samples[250]), ms(samples[9750])])


summary = {}
ordinary = rounds['ordinary']
for arm, rows in rounds.items():
    samples = list(rows.values())
    result = dict(wall_ms=ms(statistics.median(row['wall_ns'] for row in samples)))
    if arm != 'ordinary':
        result['versus_ordinary'] = paired(ordinary, rows, 'wall_ns')
        groups = ('init_open', 'complete', 'prepare') if len(samples[0]['packets']) == 3 else ('init_open', 'prepare')
        assert all(len(row['packets']) == len(groups) for row in samples)
        result['packets'] = {}
        for group, values in zip(groups, zip(*(row['packets'] for row in samples))):
            result['packets'][group] = dict(
                encoded_mb=round(statistics.median(fields[0] for fields in values) / 1e6, 3),
                work_ms=ms(statistics.median(fields[-3] for fields in values)),
                pack_ms=ms(statistics.median(fields[-2] for fields in values)),
                late_ms=ms(statistics.median(fields[-1] for fields in values)),
                ready=sum(fields[-1] <= 0 for fields in values),
            )
    if '-restore-' in arm and 'install' in rounds:
        result['versus_unrestored'] = paired(rounds['install'], rows, 'wall_ns')
        if 'lifetime_ns' in samples[0]:
            result['lifetime_versus_unrestored'] = paired(rounds['install'], rows, 'lifetime_ns')
    if arm == 'install-predicted-restore-seam' and 'install-restore-seam' in rounds:
        result['versus_restored_live'] = paired(rounds['install-restore-seam'], rows, 'wall_ns')
    if arm.startswith('install-triple'):
        for reference, name in (('install-deferred', 'duplicate_donor'), ('install-triple', 'blocking_triple'),
                                ('install-triple-index-encode', 'blocking_index')):
            if reference in rounds and arm != reference:
                result['versus_' + name] = paired(rounds[reference], rows, 'wall_ns')
    for field in ('pure_check_ns', 'lifetime_ns'):
        if field in samples[0]:
            phase = field.removesuffix('_ns')
            result[phase + '_ms'] = ms(statistics.median(row[field] for row in samples))
            if arm != 'ordinary':
                result[phase + '_versus_ordinary'] = paired(ordinary, rows, field)
    summary[arm] = result
args.output.write_text(json.dumps(dict(compiler=run['compiler'], expected=run['expected'],
                                       count=len(ordinary), summary=summary, proof=proof),
                                 indent=2) + '\n')
