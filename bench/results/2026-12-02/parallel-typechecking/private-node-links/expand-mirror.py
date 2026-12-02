#!/usr/bin/env python3
"""Add first-worker write locations to the windows already selected by the coordinator."""
import gzip
from pathlib import Path
import sys


source, trace, target = map(Path, sys.argv[1:])
page_size = 4096
with gzip.open(trace, 'rt') as stream:
    writes = {int(line.split()[2]) // page_size for line in stream
              if line.startswith('LIVE_DENSE_SYNTAX_FAULT ')}
assert writes


def intervals(pages):
    start = end = None
    for page in sorted(pages):
        if end != page:
            if start is not None:
                yield start, end
            start = page
        end = page + 1
    if start is not None:
        yield start, end


tables = {}
for line in source.read_text().splitlines():
    kind, first, last = line.split()
    first, last = int(first), int(last)
    if kind == 'T':
        table = tables[first] = (last, set(), set())
    else:
        assert kind in ('R', 'W')
        table[1 if kind == 'R' else 2].update(range(first, last))
limit, reads, old = tables[4]
assert writes <= reads and max(writes) < limit
assert writes - old
print(f'Added {len(writes - old)} observed node pages to the write set')
old.update(writes)
with target.open('w') as stream:
    for number, (count, reads, writes) in tables.items():
        print('T', number, count, file=stream)
        for kind, pages in (('R', reads), ('W', writes)):
            for first, last in intervals(pages):
                print(kind, first, last, file=stream)
