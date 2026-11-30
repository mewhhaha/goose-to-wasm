#!/usr/bin/env python3
"""Read the serial probe and estimate the bytes copied for coalesced ranges."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('log', type=Path)
p.add_argument('out', type=Path)
p.add_argument('--page', type=int, default=4096)
args = p.parse_args()

ranges = defaultdict(list)
extents = {}
for line in args.log.read_text().splitlines():
    if line.startswith('NATIVE_PARSE_RANGE '):
        _, boundary, table, first, end = line.split()
        ranges[boundary, int(table)].append((int(first), int(end)))
    elif line.startswith('NATIVE_PARSE_PROFILE '):
        _, boundary, table, pages, dirty, runs = line.split()
        extents[boundary, int(table)] = tuple(map(int, (pages, dirty, runs)))

assert set(cut for cut, table in extents) == {'launch', 'demand'}
assert set(ranges) <= set(extents)
data = {}
for cut in ('launch', 'demand'):
    tables = {}
    for (boundary, table), (pages, dirty, runs) in extents.items():
        if boundary != cut:
            continue
        spans = ranges[boundary, table]
        assert all(0 <= first < end <= pages for first, end in spans)
        assert all(a[1] < b[0] for a, b in zip(spans, spans[1:]))
        assert len(spans) == runs and sum(end-first for first, end in spans) == dirty
        grouped = {}
        for gap in (0, 2, 8, 32, 128):
            merged = []
            for first, end in spans:
                if merged and first <= merged[-1][1] + gap:
                    merged[-1][1] = end
                else:
                    merged.append([first, end])
            grouped[gap] = dict(ranges=merged, pages=sum(end-first for first, end in merged))
        tables[table] = dict(pages=pages, dirty=dirty, ranges=grouped)
    data[cut] = tables

args.out.write_text(json.dumps(dict(page=args.page, cuts=data), indent=2) + '\n')
