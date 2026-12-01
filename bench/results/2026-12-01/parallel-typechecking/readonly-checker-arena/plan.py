#!/usr/bin/env python3
"""Select large source windows read by the checker worker and quiet on both sides."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('trace', type=Path)
parser.add_argument('plan', type=Path)
parser.add_argument('summary', type=Path)
parser.add_argument('--window-pages', type=int, default=256)
args = parser.parse_args()
assert args.window_pages > 0
sizes = {}
reads = defaultdict(set)
writes = defaultdict(set)
with gzip.open(args.trace, 'rt') as trace:
    for line in trace:
        tag, *parts = line.split()
        if tag == 'LIVE_DUAL_ACCESS_TABLE':
            worker, table, count = map(int, parts)
            assert worker == 0 and sizes.setdefault(table, count) == count
        elif tag == 'LIVE_DUAL_ACCESS':
            worker, table, low, high, access = map(int, parts)
            assert worker == 0
            reads[table].update(range(low, high))
            if access & 2:
                writes[table].update(range(low, high))
        elif tag == 'LIVE_ORDERED_WRITE':
            table, low, high = map(int, parts)
            writes[table].update(range(low, high))

summary = {}
with args.plan.open('w') as plan:
    for table in (0, 3):
        selected = []
        count = sizes[table]
        for start in range(0, count, args.window_pages):
            end = min(start + args.window_pages, count)
            pages = range(start, end)
            if writes[table].isdisjoint(pages) and len(reads[table].intersection(pages)) >= len(pages) // 4:
                if selected and selected[-1][1] == start:
                    selected[-1] = (selected[-1][0], end)
                else:
                    selected.append((start, end))
        assert selected
        print('T', table, count, file=plan)
        for start, end in selected:
            print('W', start, end, file=plan)
        summary[table] = dict(tracked=count, reads=len(reads[table]),
                              selected=sum(end-start for start,end in selected),
                              selected_reads=sum(len(reads[table].intersection(range(start,end)))
                                                 for start,end in selected),
                              extents=selected)
args.summary.write_text(json.dumps(summary, indent=2) + '\n')
