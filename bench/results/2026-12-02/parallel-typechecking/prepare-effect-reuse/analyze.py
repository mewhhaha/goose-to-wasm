#!/usr/bin/env python3
"""Verify frozen outputs and summarize the matched receipt timings."""
from collections import Counter
import gzip
import json
from pathlib import Path
import runpy
from statistics import median
import sys


report, helper = map(Path, sys.argv[1:])
paired_stats = runpy.run_path(str(helper))['paired_stats']
data = json.loads(report.read_bytes())
records = {}
for row in data['rows']:
    assert row['returncode'] == 0, row
    assert row['output'] == data['expected'][row['kind']], row
    assert row['warnings'] == data['expected']['warnings'], row
    arm, index = row['arm'], row['round']
    assert (arm, index) not in records
    record = records[arm, index] = {
        'wall_ms': row['wall_ns'] / 1e6,
        'received': [],
        'published': [],
    }
    if arm == 'ordinary':
        assert row['success'] and not row['compile_installed'] and not row['checkpoints'], row
        continue
    assert not row['success'] and row['compile_installed'] and len(row['packets']) == 4, row
    assert row['checkpoints'] == [[0, 1028193, 1], [1, 1037136, 1]], row
    packet = row['packets'][-1]
    record.update(prepare_bytes=packet[0], prepare_work_ms=packet[6] / 1e6,
                  prepare_pack_ms=packet[7] / 1e6, prepare_lateness_ms=packet[8] / 1e6)

with gzip.open(report.with_suffix('.log.gz'), 'rt') as stream:
    current = None
    for line in stream:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == 'RUN':
            current = records[fields[1], int(fields[4])]
        if fields[0] == 'LIVE_PREP_SPEC_COUNT':
            current['projected_specializations'] = int(fields[-1])
        if fields[0] == 'LIVE_PREP_SPEC_REJECT':
            current['rejected'] = True
        if fields[0] == 'LIVE_EFFECT_RECEIPT_SEND':
            current['published'].append(list(map(int, fields[1:])))
        if fields[0] == 'LIVE_EFFECT_RECEIPT_APPLY':
            current['received'].append(list(map(int, fields[1:])))

arms = sorted({arm for arm, _ in records})
out = {}
for arm in arms:
    runs = {i: row for (mode, i), row in records.items() if mode == arm}
    if arm != 'ordinary':
        assert all(r.get('rejected') and r.get('projected_specializations', 0) > 0
                   for r in runs.values()), runs
    numeric = [key for key, value in next(iter(runs.values())).items() if type(value) in (float, int)]
    out[arm] = {
        'rounds': len(runs),
        'medians': {key: round(median(row[key] for row in runs.values()), 3) for key in numeric},
        'projected_specializations': dict(Counter(
            row['projected_specializations'] for row in runs.values() if 'projected_specializations' in row)),
        'received_by_token': dict(Counter(receipt[0] for row in runs.values() for receipt in row['received'])),
    }
    for reference in ('ordinary', 'install-cohort', 'install-effects'):
        if reference == arm or reference not in arms:
            continue
        out[arm]['vs_' + reference] = {
            field: paired_stats([row[field] - records[reference, i][field]
                                 for i, row in runs.items()])
            for field in numeric if field.endswith('_ms') and field in records[reference, next(iter(runs))]
        }
print(json.dumps(out, indent=2))
