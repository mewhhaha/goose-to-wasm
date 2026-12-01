#!/usr/bin/env python3
"""Compare recipient readiness, installed packets, and matched Blot2 wall time."""
import argparse
from collections import Counter, defaultdict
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
applications = defaultdict(dict)
with gzip.open(args.runs.with_suffix('.log.gz'), 'rt') as raw:
    for line in raw:
        values = line.split()
        if values[:1] == ['RUN']:
            _, arm, jobs, kind, index = values
            key = arm, int(jobs), kind, int(index)
        elif values[:1] == ['LIVE_CALLEE_REUSE']:
            _, target, source, effects, lead = values
            assert target == source
            applications[key][int(target)] = dict(effects=int(effects), lead_ns=int(lead))

rounds = defaultdict(dict)
proof = []
for row in data['rows']:
    arm, jobs, kind, index = key = row['arm'], row['jobs'], row['kind'], row['round']
    assert row['returncode'] == 0 and row['output'] == data['expected'][kind], row
    assert row['warnings'] == data['expected']['warnings'], row
    value = row | {'receipts': applications[key]}
    if index < 0:
        proof.append(dict(arm=arm, jobs=jobs, kind=kind, checkpoints=row['checkpoints'],
                          output=row['output'], warnings=row['warnings'],
                          success=row['success'], receipts=applications[key]))
    else:
        rounds[arm][index] = value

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
        accepted = [row for row in samples if row['success']]
        result['all_checkpoints_installed'] = len(accepted)
        result['versus_ordinary'] = paired(rounds['ordinary'], rows, 'wall_ns')
        if arm != 'install' and 'install' in rounds:
            result['versus_prior_pipeline'] = paired(rounds['install'], rows, 'wall_ns')
        result['receipts'] = Counter(str(target) for row in samples for target in row['receipts'])
        result['receipt_lead_ms'] = {
            str(target): ms(statistics.median(row['receipts'][target]['lead_ns']
                                             for row in samples if target in row['receipts']))
            for target in sorted({target for row in samples for target in row['receipts']})
        }
        if accepted:
            values = [row['packets'][-1] for row in accepted]
            result['prepare_worker_ms'] = ms(statistics.median(v[-3] for v in values))
            result['prepare_encode_ms'] = ms(statistics.median(v[-2] for v in values))
            result['prepare_late_ms'] = ms(statistics.median(v[-1] for v in values))
            result['prepare_bytes'] = statistics.median(v[0] for v in values)
            result['ready_at_prepare'] = sum(v[-1] <= 0 for v in values)
    for field in ('pure_check_ns', 'lifetime_ns'):
        if field in samples[0]:
            phase = field.removesuffix('_ns')
            result[phase + '_ms'] = ms(statistics.median(row[field] for row in samples))
            if arm != 'ordinary':
                result[phase + '_versus_ordinary'] = paired(rounds['ordinary'], rows, field)
            if arm not in ('ordinary', 'install') and 'install' in rounds:
                result[phase + '_versus_prior_pipeline'] = paired(rounds['install'], rows, field)
    summary[arm] = result

args.output.write_text(json.dumps(dict(compiler=data['compiler'], expected=data['expected'],
                                       count=len(rounds['ordinary']), summary=summary, proof=proof),
                                 indent=2) + '\n')
