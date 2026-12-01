#!/usr/bin/env python3
"""Check path coverage and summarize the directory's writer and join costs."""
import argparse
import gzip
import json
from pathlib import Path
import runpy

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('report', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
here = Path(__file__).resolve().parent
proof = runpy.run_path(str(here.parent / 'batched-replay/batch-evaluate.py'))
joins = runpy.run_path(str(here.parent / 'checker-join-arenas/analyze.py'))
groups = joins['collect'](args.report, proof['runs'])
with gzip.open(args.report.with_suffix('.log.gz'), 'rt') as log:
    for line in log:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == 'RUN':
            _, arm, jobs, kind, index = fields
            key = int(index) if int(index) >= 0 else f'{jobs}-{kind}'
            data = groups[arm][key]
            metrics = data['metrics']
            modes = data['modes']
            if arm != 'ordinary':
                for table in ('node_maps', 'node_write', 'encoding'):
                    metrics[table] = 0
                modes['directories'] = []
                for key in ('open', 'complete', 'prepare'):
                    metrics[f'{key}_encoding'] = 0
        elif fields[0] == 'LIVE_NODE_DIRECTORY':
            _, stage, where, scanned, symbols, scopes, rewrites, elapsed = fields
            assert where == arm.rsplit('-', 1)[-1]
            sizes = list(map(int, (scanned, symbols, scopes, rewrites)))
            assert all(0 < size <= sizes[0] for size in sizes)
            modes['directories'].append(sizes)
            metrics['directory'] = metrics.get('directory', 0) + int(elapsed)
        elif fields[0] == 'LIVE_NODE_PROJECT':
            _, _, _, _, planning, _, prefix, appends = fields
            metrics['node_maps'] += int(planning)
            metrics['node_write'] += int(prefix) + int(appends)

for row in proof['runs'](args.report):
    if row['arm'] == 'ordinary':
        continue
    index = row['round'] if row['round'] >= 0 else f'{row["jobs"]}-{row["kind"]}'
    data = groups[row['arm']][index]
    metrics, modes = data['metrics'], data['modes']
    counts = len(modes['directories'])
    assert counts == (3 if '-directory-' in row['arm'] else 0)
    for key, packet in zip(('open', 'complete', 'prepare'), row['packets'], strict=True):
        metrics[f'{key}_encoding'] = packet[-2]
        metrics['encoding'] += packet[-2]
    metrics['map_and_packet_ready'] = metrics['node_maps'] + sum(
        max(0, metrics[f'{key}_ready']) for key in ('open', 'complete', 'prepare'))

result = joins['summary'](groups, proof['estimate'],
                          ('ordinary', 'install-replay-scratch-keyed-scopes-stable'))
args.output.write_text(json.dumps(result, indent=2) + '\n')
