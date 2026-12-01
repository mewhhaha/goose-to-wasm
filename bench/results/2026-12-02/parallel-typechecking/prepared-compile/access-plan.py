#!/usr/bin/env python3
"""Build a guarded copy plan from the private worker's observed first touches."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys


trace, output = map(Path, sys.argv[1:])
output.mkdir(exist_ok=True)
result = []
cases = {}
with gzip.open(trace, 'rt') as stream:
    for line in stream:
        fields = line.split()
        if not fields:
            continue
        tag, *values = fields
        if tag == 'RUN':
            _, jobs, kind, _ = values
            assert (kind, jobs) not in cases
            entry = dict(extents={}, spans=defaultdict(list))
            cases[kind, jobs] = entry
        elif tag == 'LIVE_CHECKOUT_ACCESS_PAGE':
            entry['page'] = int(values[0])
        elif tag == 'LIVE_CHECKOUT_COPIED':
            entry['copied'] = int(values[0])
        elif tag == 'LIVE_CHECKOUT_ACCESS_EXTENT':
            slot, _, pages = map(int, values)
            assert slot not in entry['extents']
            entry['extents'][slot] = pages
        elif tag == 'LIVE_CHECKOUT_ACCESS_RUN':
            slot, first, end, phase = map(int, values)
            assert 0 <= first < end <= entry['extents'][slot]
            entry['spans'][slot].append((first, end, phase))

for (kind, jobs), entry in cases.items():
    plan = []
    counts = dict(setup=0, check=0, publish=0)
    for slot, pages in entry['extents'].items():
        plan.append(f'E {slot} {pages}')
        spans = []
        for first, end, phase in entry['spans'][slot]:
            counts[('setup', 'check', 'publish')[phase-1]] += (end-first)*entry['page']
            assert not spans or spans[-1][1] <= first
            if spans and spans[-1][1] == first:
                spans[-1] = spans[-1][0], end
            else:
                spans.append((first, end))
        plan.extend(f'R {first} {end}' for first, end in spans)
    (output / f'touched-{kind}-{jobs}.txt').write_text('\n'.join(plan) + '\n')
    observed = sum(counts.values())
    assert 0 < observed <= entry['copied']
    result.append(dict(kind=kind, jobs=int(jobs), original_bytes=entry['copied'],
                       observed_bytes=observed, extent_count=len(entry['extents']),
                       first_touch_bytes=counts))
print(json.dumps(result, indent=2))
