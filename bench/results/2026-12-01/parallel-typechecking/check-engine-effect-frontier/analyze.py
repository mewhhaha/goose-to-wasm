#!/usr/bin/env python3
"""Locate ordinary effect reads that see a different shared-storage state."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys


trace, stats = map(Path, sys.argv[1:])
names = {x['id']: x['name'] for x in json.loads(stats.read_text())['function_names']}
roots = [5034, 5073, 5074, 5171, 5787, 5788, 5849, 5850]
data = None
with gzip.open(trace, 'rt') as f:
    for line in f:
        fields = line.split()
        if line.startswith('RUN '):
            data = [dict(reads=[], notes=[], events={}) for _ in range(2)]
        if line.startswith('LIVE_ENGINE_LANE_BASE '):
            _, _, original_nodes, original_tokens, _ = map(int, fields[1:])
        if line.startswith('LIVE_ENGINE_LANE_BODY '):
            side, rank, depth, fn, token, begin, end, key, key2 = map(int, fields[1:])
            if end:
                data[side]['events'][fn] = (token, begin, end, key, key2)
        elif line.startswith('LIVE_ENGINE_LANE_READ '):
            side, ns, fn, call, token, callee, source, checked, count, mask = map(int, fields[1:])
            data[side]['reads'].append(dict(ns=ns, fn=fn, call=call, token=token,
                                           callee=callee, callee_token=source,
                                           checked=bool(checked), count=count, mask=mask))
        elif line.startswith('LIVE_ENGINE_LANE_NOTE '):
            side, ns, fn, root, kind, call, callee = map(int, fields[1:])
            data[side]['notes'].append(dict(ns=ns, fn=fn, root=root, kind=kind,
                                           call=call, callee=callee))


def describe(record):
    return dict(**record, name=names.get(record['fn']), callee_name=names.get(record['callee']))


def elements(mask):
    return [(root, kind) for i, root in enumerate(roots) for j, kind in enumerate((0, 2))
            if (mask >> (i * 2 + j)) & 1]


def identify(side, fn):
    if fn < original_nodes:
        return fn,
    info = data[side]['events'].get(fn)
    return (info[3], info[4]) if info and info[3] else None


def key(side, call):
    owner = identify(side, call['fn'])
    callee = identify(side, call['callee'])
    if owner is not None and callee is not None and call['token'] < original_tokens:
        return owner, callee, call['token']
    return None


report = {}
for root in (244625, 286275, 294074):
    windows = [branch['events'][root][1:3] for branch in data]
    reads = [defaultdict(list), defaultdict(list)]
    for side in range(2):
        for row in data[side]['reads']:
            if not windows[side][0] <= row['ns'] <= windows[side][1]:
                continue
            identity = key(side, row)
            if identity is not None:
                reads[side][identity].append(row)
    mismatches = []
    for identity, rows in reads[0].items():
        other = reads[1].get(identity)
        if len(rows) == 1 and other and len(other) == 1 and rows[0]['mask'] != other[0]['mask']:
            a, b = rows[0], other[0]
            mismatches.append(dict(ordered=describe(a), worker=describe(b),
                                   ordered_only=elements(a['mask'] & ~b['mask']),
                                   worker_only=elements(b['mask'] & ~a['mask'])))
    report[root] = dict(read_key_counts=list(map(len, reads)),
                        mismatches=sorted(mismatches, key=lambda x:x['ordered']['ns']))
    for side in range(2):
        first = {}
        for note in data[side]['notes']:
            if windows[side][0] <= note['ns'] <= windows[side][1]:
                first.setdefault(note['root'], describe(note))
        report[root]['first_ordered' if side == 0 else 'first_worker'] = first
print(json.dumps(report, indent=2))
