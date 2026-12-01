#!/usr/bin/env python3
"""Summarize complete's packet timing and prove the requested encoders ran."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import statistics

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('runs', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
data = json.loads(args.runs.read_text())
traces = {}
with gzip.open(args.runs.with_suffix('.log.gz'), 'rt') as raw:
    for line in raw:
        words = line.split()
        if not words:
            continue
        if words[0] == 'RUN':
            _, arm, jobs, kind, index = words
            trace = traces[arm, int(jobs), kind, int(index)] = dict(tables={})
        elif words[0] == 'LIVE_COMPLETE_PACK_PHASES':
            trace['phases'] = list(map(int, words[1:]))
        elif words[0] == 'LIVE_COMPLETE_PACK_TABLE':
            table, elapsed, updates, indexed = map(int, words[1:])
            trace['tables'][table] = dict(elapsed=elapsed, updates=updates, indexed=indexed)
        elif words[0] == 'LIVE_COMPLETE_NODE_RANGES':
            trace['node_ranges'] = list(map(int, words[1:]))
        elif words[0] == 'LIVE_COMPLETE_PACK_SHARDS':
            trace['lanes'] = list(map(int, words[1:]))

arms = defaultdict(list)
proofs = []
for row in data['rows']:
    arm, jobs, kind, index = row['arm'], row['jobs'], row['kind'], row['round']
    assert row['success'] and row['output'] == data['expected'][kind], row
    assert row['warnings'] == data['expected']['warnings'], row
    if arm == 'ordinary':
        continue
    trace = traces[arm, jobs, kind, index]
    uses_lanes = arm.endswith(('-complete-shards', '-complete-both', '-complete-ranges'))
    assert ('lanes' in trace) == (uses_lanes and jobs >= 4), (row, trace)
    uses_ranges = arm.endswith('-complete-ranges') and jobs >= 8
    assert ('node_ranges' in trace) == uses_ranges, (row, trace)
    assert len(row['packets']) == 3, row
    if index < 0:
        proofs.append(dict(arm=arm, jobs=jobs, kind=kind, checkpoints=row['checkpoints'],
                           lanes=trace.get('lanes'), node_ranges=trace.get('node_ranges')))
    else:
        arms[arm].append((row, trace))


def median_ms(values):
    return round(statistics.median(values) / 1e6, 3)


summary = {}
for arm, samples in arms.items():
    packets = [row['packets'][1] for row, _ in samples]
    counts = Counter((packet[0], packet[3]) for packet in packets)
    phases = [trace['phases'] for _, trace in samples if 'phases' in trace]
    stages = ('setup', 'tables', 'join_nodes', 'join_and_copy_indexes', 'tags', 'index_worker')
    names = [name for name in samples[0][1]['tables']]
    summary[arm] = dict(
        checks=len(samples),
        bytes_and_rows=[(size, rows, count) for (size, rows), count in sorted(counts.items())],
        complete_worker_ms=median_ms(packet[-3] for packet in packets),
        complete_encode_ms=median_ms(packet[-2] for packet in packets),
        complete_late_ms=median_ms(packet[-1] for packet in packets),
        complete_ready=sum(packet[-1] <= 0 for packet in packets),
        phases_ms={name: median_ms(values) for name, values in zip(stages, zip(*phases))},
        tables_ms={name: median_ms(trace['tables'][name]['elapsed'] for _, trace in samples)
                   for name in names},
    )
args.output.write_text(json.dumps(dict(summary=summary, proof=proofs), indent=2) + '\n')
