#!/usr/bin/env python3
"""Map recorded first writes to their generated field and function."""
from bisect import bisect_right
from collections import Counter
import gzip
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys


compiler, trace = map(Path, sys.argv[1:])
listing = subprocess.check_output(['nm', '-n', '-S', '--defined-only', compiler], text=True)
symbols = []
for line in listing.splitlines():
    fields = line.split()
    if len(fields) == 4 and fields[2] in ('t', 'T', 'w', 'W'):
        start = int(fields[0], 16)
        size = int(fields[1], 16)
        if size:
            symbols.append((start, start + size, fields[-1]))
starts = [start for start, _, _ in symbols]
assert starts == sorted(starts)
offsets = [0, 8, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60]
names = ('integer', 'flags', 'kind', 'token', 'first', 'last', 'next', 'left',
         'right', 'third', 'type_id', 'symbol', 'scope', 'aux')
fields = Counter()
functions = Counter()
locations = Counter()
with gzip.open(trace, 'rt') as stream:
    for line in stream:
        if not line.startswith('LIVE_DENSE_SYNTAX_FAULT '):
            continue
        _, pc, offset = line.split()
        address = int(pc, 16)
        at = bisect_right(starts, address) - 1
        function = symbols[at][2] if at >= 0 and address < symbols[at][1] else 'outside executable'
        field = names[bisect_right(offsets, int(offset) % 64) - 1]
        fields[field] += 1
        functions[function] += 1
        locations[(function, field)] += 1
assert fields and sum(fields.values()) == sum(functions.values())
with compiler.open('rb') as binary:
    digest = file_digest(binary, 'sha256').hexdigest()
print(json.dumps(dict(compiler=digest, faults=sum(fields.values()), fields=fields.most_common(),
                      functions=functions.most_common(), sites=[(f, field, count)
                                                                for (f, field), count in locations.most_common()]),
                 indent=2))
