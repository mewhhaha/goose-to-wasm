#!/usr/bin/env python3
"""Select the union of inherited pages touched by the late checker batch."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('output', type=Path)
parser.add_argument('traces', type=Path, nargs='+')
parser.add_argument('--halo', type=int, default=0)
parser.add_argument('--merge-gap', type=int, default=0)
parser.add_argument('--complete', action='store_true')
args = parser.parse_args()
assert args.halo >= 0 and args.merge_gap >= 0
sizes = {}
pages = defaultdict(set)
for path in args.traces:
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            if line.startswith('LIVE_ENGINE_LANE_IMAGE_REGION '):
                slot, count = map(int, line.split()[1:])
                assert sizes.setdefault(slot, count) == count
            elif line.startswith('LIVE_ENGINE_LANE_IMAGE_TOUCH '):
                slot, first, end = map(int, line.split()[1:])
                pages[slot].update(range(max(0, first - args.halo), min(sizes[slot], end + args.halo)))
assert sizes and any(pages.values())

def ranges(selected):
    start = end = None
    for page in sorted(selected):
        if end is None or page > end + args.merge_gap:
            if start is not None:
                yield start, end
            start = page
        end = page + 1
    if start is not None:
        yield start, end

with args.output.open('w') as stream:
    for slot, count in sorted(sizes.items()):
        selected = pages[slot]
        if not args.complete and len(selected) == count:
            continue
        print('T', slot, count, file=stream)
        for first, end in ranges(selected):
            print('R', first, end, file=stream)
print(json.dumps({slot: dict(total=count, touched=len(pages[slot]),
                            selected=sum(end-start for start,end in ranges(pages[slot])),
                            runs=len(list(ranges(pages[slot]))))
                  for slot, count in sorted(sizes.items())}, indent=2))
