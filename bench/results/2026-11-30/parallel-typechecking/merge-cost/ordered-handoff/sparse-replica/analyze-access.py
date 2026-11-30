#!/usr/bin/env python3
"""Intersect the worker's inherited reads and writes with coordinator dirty pages."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('trace', type=Path)
parser.add_argument('compiler_c', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()

names = {int(number): name for name, number in re.findall(
    r'^#define (T_[CP]_\w+) (\d+)$', args.compiler_c.read_text(), re.M)}
worker = defaultdict(set)
written = defaultdict(set)
coordinator = defaultdict(set)
watched = {}
with gzip.open(args.trace, 'rt') as stream:
    for line in stream:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == 'LIVE_ORDERED_WRITE':
            table, first, end = map(int, fields[1:])
            coordinator[table].update(range(first, end))
        elif fields[0] == 'LIVE_WORKER_ACCESS':
            table, first, end, kind = map(int, fields[1:])
            worker[table].update(range(first, end))
            if kind & 2:
                written[table].update(range(first, end))
        elif fields[0] == 'LIVE_WORKER_ACCESS_TABLE':
            table, size = map(int, fields[1:])
            watched[table] = size

assert watched and coordinator
rows = []
for table in sorted(watched, key=lambda table: (-len(coordinator[table]), table)):
    pages = watched[table]
    parent_writes = coordinator[table] & set(range(pages))
    touched = worker[table]
    assert all(0 <= page < pages for page in touched)
    rows.append(dict(table=table, name=names[table], watched=pages,
                     coordinator_dirty=len(parent_writes), worker_accessed=len(touched),
                     worker_written=len(written[table]),
                     coordinator_only=len(parent_writes - touched),
                     overlap=len(parent_writes & touched)))
args.output.write_text(json.dumps(rows, indent=2) + '\n')
for row in rows:
    if row['coordinator_dirty']:
        print(*(row[field] for field in ('name', 'watched', 'coordinator_dirty', 'worker_accessed',
                                         'worker_written', 'coordinator_only', 'overlap')))
