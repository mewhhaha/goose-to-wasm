#!/usr/bin/env python3
"""Select guarded private table pages using one separate access diagnostic."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('trace', type=Path)
parser.add_argument('footprint', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--omit-touched-page', action='store_true')
args = parser.parse_args()

rows = json.loads(args.footprint.read_text())
keep = {'T_P_nodes', 'T_P_types', 'T_P_symbols'}
selected = {row['table']: row['watched'] for row in rows
            if row['coordinator_dirty'] >= 64 or row['name'] in keep}
access = defaultdict(list)
with gzip.open(args.trace, 'rt') as stream:
    for line in stream:
        fields = line.split()
        if fields and fields[0] == 'LIVE_WORKER_ACCESS':
            table, first, end, _ = map(int, fields[1:])
            if table in selected:
                access[table].append((first, end))
if args.omit_touched_page:
    # Omit an actually read group from the node table. The other kept
    # groups must not reopen that group through write tracking expansion.
    table = next(row['table'] for row in rows if row['name'] == 'T_P_nodes')
    first = access[table][0][0] & ~3
    end = first + 4
    access[table] = [part for start, stop in access[table] for part in
                     ((start, min(first, stop)), (max(start, end), stop)) if part[0] < part[1]]

with args.output.open('w') as stream:
    for table, count in sorted(selected.items()):
        print('T', table, count, file=stream)
        for first, end in access[table]:
            print('R', first, end, file=stream)
