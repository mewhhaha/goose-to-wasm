#!/usr/bin/env python3
"""Compare ordered join costs and cold time across matching Blot2 rounds."""
import argparse
from collections import defaultdict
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
joins = defaultdict(list)
with gzip.open(args.runs.with_suffix('.log.gz'), 'rt') as raw:
    for line in raw:
        parts = line.split()
        if not parts:
            continue
        if parts[0] == 'RUN':
            _, arm, jobs, kind, index = parts
            key = arm, int(jobs), kind, int(index)
        elif parts[0] == 'NATIVE_OWNERSHIP':
            match, mapping, late = map(int, parts[-4:-1])
            joins[key].append(dict(match_ns=match, maps_ns=mapping, tape_late_ns=late, report_ns=0))
        elif parts[0] == 'LIVE_ALIAS_REPORT':
            joins[key][-1]['report_ns'] = int(parts[1])

rounds = defaultdict(dict)
proof = []
for row in data['rows']:
    arm, jobs, kind, index = key = row['arm'], row['jobs'], row['kind'], row['round']
    assert row['success'], row
    if index < 0:
        proof.append(dict(arm=arm, jobs=jobs, kind=kind, checkpoints=row['checkpoints'],
                          output=row['output'], warnings=row['warnings']))
        continue
    rounds[arm][index] = row | {'join': joins[key]}
    assert len(joins[key]) == (0 if arm == 'ordinary' else 3), row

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
for arm, rows in rounds.items():
    samples = list(rows.values())
    result = dict(wall_ms=ms(statistics.median(row['wall_ns'] for row in samples)))
    if arm != 'ordinary':
        result['versus_ordinary'] = paired(rounds['ordinary'], rows, 'wall_ns')
        if arm != 'install' and 'install' in rounds:
            result['versus_prior_join'] = paired(rounds['install'], rows, 'wall_ns')
        result['join'] = []
        for ordinal in range(3):
            values = [row['join'][ordinal] for row in samples]
            result['join'].append({
                field.removesuffix('_ns') + '_ms': ms(statistics.median(row[field] for row in values))
                for field in values[0]
            } | {
                'packet_late_ms': ms(statistics.median(row['packets'][ordinal][-1] for row in samples)),
                'total_measured_ms': ms(statistics.median(sum(row[k] for k in ('match_ns', 'maps_ns', 'report_ns'))
                                                           for row in values)),
            })
    for field in ('pure_check_ns', 'lifetime_ns'):
        if field in samples[0]:
            phase = field.removesuffix('_ns')
            result[phase + '_ms'] = ms(statistics.median(row[field] for row in samples))
            if arm != 'ordinary':
                result[phase + '_versus_ordinary'] = paired(rounds['ordinary'], rows, field)
            if arm not in ('ordinary', 'install') and 'install' in rounds:
                result[phase + '_versus_prior_join'] = paired(rounds['install'], rows, field)
    summary[arm] = result

args.output.write_text(json.dumps(dict(compiler=data['compiler'], expected=data['expected'],
                                       count=len(rounds['ordinary']), summary=summary, proof=proof),
                                 indent=2) + '\n')
