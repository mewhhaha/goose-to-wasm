#!/usr/bin/env python3
"""Batch the coordinator's measured page writes into writable prefault ranges."""
import argparse
from collections import defaultdict
import gzip
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('trace', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--gap', type=int, default=2)
p.add_argument('--minimum-pages', type=int, default=64)
args = p.parse_args()
ranges = defaultdict(list)
with gzip.open(args.trace, 'rt') as f:
    for line in f:
        if line.startswith('LIVE_ORDERED_WRITE '):
            table, first, end = map(int, line.split()[1:])
            ranges[table].append((first, end))
assert ranges

with args.output.open('w') as f:
    for table, rows in sorted(ranges.items(), key=lambda item: -sum(b-a for a,b in item[1])):
        dirty = sum(b-a for a,b in rows)
        if dirty < args.minimum_pages:
            continue
        merged = []
        for first, end in sorted(rows):
            if merged and first <= merged[-1][1] + args.gap:
                merged[-1] = merged[-1][0], max(end, merged[-1][1])
            else:
                merged.append((first, end))
        print(table, dirty, sum(b-a for a,b in merged), len(merged))
        for first, end in merged:
            print(table, first, end, file=f)
