#!/usr/bin/env python3
"""Summarize paired packet and compiler timings for the two streamed checkpoints."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('report', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--spans', action='store_true')
args = parser.parse_args()
parent = Path(__file__).resolve().parent.parent
estimate = runpy.run_path(str(parent / 'batched-replay/batch-evaluate.py'))['estimate']
report = json.loads(args.report.read_text())
arms = defaultdict(dict)
for row in report['rows']:
    assert row['success'], row
    if row['round'] < 0:
        continue
    metrics = {field.removesuffix('_ns'): row[field] for field in
               ('wall_ns', 'pure_check_ns', 'lifetime_ns') if field in row}
    for checkpoint, packet in zip(('open', 'complete'), row['packets']):
        metrics[f'{checkpoint}_bytes'] = packet[0]
        metrics[f'{checkpoint}_encode'] = packet[-2]
        metrics[f'{checkpoint}_ready'] = packet[-1]
    arms[row['arm']][row['round']] = metrics

if args.spans:
    metrics = None
    with gzip.open(args.report.with_suffix('.log.gz'), 'rt') as log:
        for line in log:
            if line.startswith('RUN '):
                _, arm, jobs, kind, index = line.split()
                index = int(index)
                metrics = arms[arm][index] if index >= 0 else None
            elif metrics is not None and line.startswith('LIVE_CHECKPOINT_SPAN '):
                _, span, wall, user, system, minor = line.split()
                metrics[f'{span}_wall'] = int(wall)
                metrics[f'{span}_system'] = int(system)
                metrics[f'{span}_user'] = int(user)
    for rows in arms.values():
        for metrics in rows.values():
            metrics['through_return'] = metrics['prefix_wall'] + metrics['join_wall']
            if 'complete_ready' in metrics:
                metrics['join_without_packet_wait'] = metrics['join_wall'] - max(0, metrics['complete_ready'])

summary = {}
for arm, rows in arms.items():
    fields = set.intersection(*(set(row) for row in rows.values()))
    result = dict(medians={name: median(row[name] for row in rows.values()) / 1e6
                          for name in sorted(fields)}, paired={})
    for baseline in ('ordinary', 'install'):
        if baseline == arm or baseline not in arms:
            continue
        reference = arms[baseline]
        assert reference.keys() == rows.keys()
        comparable = fields.intersection(*(set(row) for row in reference.values()))
        result['paired'][baseline] = {
            name: estimate([row[name] - reference[index][name] for index, row in rows.items()])
            for name in sorted(comparable) if not name.endswith('_bytes')}
    summary[arm] = result
args.output.write_text(json.dumps(summary, indent=2) + '\n')
