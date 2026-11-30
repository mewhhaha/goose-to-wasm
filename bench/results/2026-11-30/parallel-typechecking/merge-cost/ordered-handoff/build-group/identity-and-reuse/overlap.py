#!/usr/bin/env python3
"""Select disjoint worker checks with distinct earlier coordinator results."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('trace', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--exclude', type=Path)
parser.add_argument('--waiting', action='store_true')
args = parser.parse_args()

by_side = defaultdict(lambda: defaultdict(list))
with gzip.open(args.trace, 'rt') as stream:
    for line in stream:
        fields = line.split()
        if fields and fields[0] == 'NATIVE_BODY_FRAME':
            side = fields[1]
            function, token, begin, end, bodies = map(int, fields[2:])
            if token >= 0 and bodies:
                by_side[side][token].append((function, begin, end, bodies))
assert by_side['P'] and by_side['W']
excluded = set(json.loads(args.exclude.read_text())) if args.exclude else set()
options = []
for token in by_side['P'].keys() & by_side['W'].keys():
    ordered, worker = by_side['P'][token], by_side['W'][token]
    if token in excluded or len({frame[0] for frame in ordered + worker}) != 1:
        continue
    _, _, ready, _ = min(ordered, key=lambda frame: frame[1])
    function, begin, end, bodies = min(worker, key=lambda frame: frame[1])
    if bodies < 3 or (ready >= begin and not args.waiting):
        continue
    saved = end - max(begin, ready)
    if saved > 30_000:
        options.append(dict(token=token, function=function, begin=begin, end=end,
                            bodies=bodies, ready=ready, saved_ns=saved))

selected = []
for option in sorted(options, key=lambda row: (-row['saved_ns'], row['token'])):
    if any(option['begin'] < row['end'] and row['begin'] < option['end'] for row in selected):
        continue
    selected.append(option)
    if len(selected) == 72:
        break

args.output.write_text(json.dumps(dict(waiting=args.waiting, eligible=len(options), selected=selected,
                                       total_ns=sum(row['saved_ns'] for row in selected)), indent=2) + '\n')
print(len(options), len(selected), round(sum(row['saved_ns'] for row in selected) / 1e6, 3))
