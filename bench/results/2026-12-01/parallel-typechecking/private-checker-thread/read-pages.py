#!/usr/bin/env python3
"""Collect the frozen worker's actually accessed pages for the private checkout."""
import argparse
from collections import defaultdict
import gzip
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('inventory', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--halo', type=int, default=1)
args = p.parse_args()
assert args.halo >= 0
sizes = {}
reads = defaultdict(set)
for line in gzip.open(args.inventory, 'rt'):
    tag, *fields = line.split()
    if tag == 'LIVE_DUAL_ACCESS':
        side, table, first, end, _ = map(int, fields)
        assert side == 0
        reads[table].update(range(first, end))
    elif tag == 'LIVE_DUAL_ACCESS_TABLE':
        side, table, count = map(int, fields)
        assert side == 0 and sizes.setdefault(table, count) == count
assert sizes and reads
with args.output.open('w') as out:
    for table, count in sorted(sizes.items()):
        if count <= 16:
            continue
        pages = {p for page in reads[table]
                 for p in range(max(0, page - args.halo), min(count, page + args.halo + 1))}
        if len(pages) == count:
            continue
        print('T', table, count, file=out)
        start = last = -2
        for page in sorted(pages):
            if page != last + 1:
                if start >= 0:
                    print('R', start, last + 1, file=out)
                start = page
            last = page
        if start >= 0:
            print('R', start, last + 1, file=out)
