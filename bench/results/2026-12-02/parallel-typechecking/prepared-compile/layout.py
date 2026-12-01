#!/usr/bin/env python3
"""Save the selected page and extent layout for each checked configuration."""
from collections import defaultdict
import gzip
from pathlib import Path
import sys


source, directory = map(Path, sys.argv[1:])
layouts = defaultdict(list)
with gzip.open(source, 'rt') as stream:
    for line in stream:
        if line.startswith('RUN '):
            _, arm, jobs, kind, sample = line.split()
        elif line.startswith('LIVE_CHECKOUT_LAYOUT '):
            records = layouts[kind, jobs, sample]
            records.append(line.removeprefix('LIVE_CHECKOUT_LAYOUT '))
assert layouts
for (kind, jobs, sample), records in layouts.items():
    header, size, extents, blocks = records[0].split()
    assert header == 'H' and len(records) == 1 + int(extents) + int(blocks)
    path = directory / f'layout-{kind}-{jobs}.txt'
    if path.exists():
        assert path.read_text() == ''.join(records), path
    else:
        path.write_text(''.join(records))
    print(kind, jobs, sample, int(size), extents, blocks, path)
