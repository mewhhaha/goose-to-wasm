#!/usr/bin/env python3
"""Compare checking, staging, and cold timing from matched checkout runs."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('report', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--compare', action='append', default=[])
args = p.parse_args()
here = Path(__file__).resolve().parent
estimate = runpy.run_path(str(here.parent / 'batched-replay/batch-evaluate.py'))['estimate']
report = json.loads(args.report.read_text())
arms = defaultdict(dict)
for row in report['rows']:
    assert row['success'], row
    if row['round'] < 0:
        continue
    arm, index = row['arm'], row['round']
    assert index not in arms[arm]
    metrics = {field.removesuffix('_ns'): row[field] for field in
               ('wall_ns', 'pure_check_ns', 'lifetime_ns') if field in row}
    for name in ('prefix', 'join'):
        for field in ('wall_ns', 'user_ns', 'system_ns'):
            if name in row:
                metrics[name + '_' + field.removesuffix('_ns')] = row[name][field]
    if 'join' in row:
        metrics['through_demand'] = metrics['prefix_wall'] + metrics['join_wall']
    if row['packet']:
        metrics['check_worker'], metrics['pack'], metrics['ready_relative_to_demand'] = row['packet'][-3:]
    arms[arm][index] = metrics

with gzip.open(args.report.with_suffix('.log.gz'), 'rt') as log:
    for line in log:
        fields = line.split()
        if not fields:
            continue
        tag, *parts = fields
        if tag == 'RUN':
            arm, jobs, kind, index = parts
            index = int(index)
            metrics = arms[arm][index] if index >= 0 else None
        elif metrics is not None and tag == 'LIVE_CHECKOUT_START':
            extents, size, duration = map(int, parts)
            metrics['setup'] = duration
            metrics['image_mb'] = size
        elif metrics is not None and tag == 'LIVE_CHECKOUT_COPIED':
            metrics['copied_mb'] = int(parts[0])
        elif metrics is not None and tag == 'LIVE_CHECKOUT_RECLAIM':
            metrics['reclaim'] = int(parts[0])
        elif metrics is not None and tag == 'LIVE_CHECKOUT_BORROWED':
            metrics['borrowed_mb'] = int(parts[0])
        elif metrics is not None and tag in ('LIVE_ARENA_PRIVATE', 'LIVE_ARENA_READONLY'):
            _, size, duration = map(int, parts)
            metrics['arena_frozen_mb'] = size
            metrics['arena_freeze'] = duration

first = arms.get('ordinary') or next(iter(arms.values()))
summary = {}
for arm, rows in arms.items():
    assert rows.keys() == first.keys()
    fields = set.intersection(*(set(row) for row in rows.values()))
    s = dict(medians={field: median(row[field] for row in rows.values()) / 1e6
                      for field in sorted(fields)})
    s['paired'] = {}
    for baseline in ('ordinary', 'mirror-indexes', 'checkout', 'sparse-checkout', *args.compare):
        if baseline == arm or baseline not in arms:
            continue
        counterpart = arms[baseline]
        comparable = fields.intersection(*(set(row) for row in counterpart.values()))
        s['paired'][baseline] = {
            field: estimate([row[field] - counterpart[index][field] for index, row in rows.items()])
            for field in sorted(comparable) if not field.endswith('_mb')
        }
    summary[arm] = s
args.output.write_text(json.dumps(summary, indent=2) + '\n')
