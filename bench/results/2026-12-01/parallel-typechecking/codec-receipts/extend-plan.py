#!/usr/bin/env python3
"""Add the worker's observed reads to the existing guarded plan."""
import argparse
import gzip
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('plan', type=Path)
p.add_argument('output', type=Path)
p.add_argument('traces', type=Path, nargs='+')
args = p.parse_args()
tables = {}
for line in args.plan.read_text().splitlines():
    kind, first, last = line.split()
    if kind == 'T':
        table = int(first)
        tables[table] = (int(last), set(), set())
    else:
        pages = tables[table][1 if kind == 'R' else 2]
        pages.update(range(int(first), int(last)))

new = {table: set() for table in tables}
for trace in args.traces:
    for line in gzip.open(trace, 'rt'):
        if line.startswith('LIVE_DUAL_ACCESS_TABLE '):
            _, _, table, pages = line.split()
            number = int(table)
            if number in tables:
                assert tables[number][0] == int(pages), line
        if line.startswith('LIVE_DUAL_ACCESS '):
            _, _, table, first, last, _ = line.split()
            number = int(table)
            if number in tables:
                new[number].update(range(int(first), int(last)))


def spans(pages):
    first = prior = None
    for page in sorted(pages):
        if prior is None or prior + 1 != page:
            if prior is not None:
                yield first, prior + 1
            first = page
        prior = page
    if prior is not None:
        yield first, prior + 1


with args.output.open('w') as stream:
    for table, (count, reads, writes) in tables.items():
        assert all(0 <= i < count for i in new[table])
        added = new[table] - reads
        if added:
            print(table, len(added))
        print('T', table, count, file=stream)
        for start, end in spans(reads | added):
            print('R', start, end, file=stream)
        for start, end in spans(writes):
            print('W', start, end, file=stream)
