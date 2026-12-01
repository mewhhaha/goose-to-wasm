#!/usr/bin/env python3
"""Attribute complete's worker time to its recorded function frames."""
import argparse
import gzip
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('trace', type=Path)
p.add_argument('producers', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
allocator_tokens = {int(line.split()[1]) for line in args.producers.read_text().splitlines()}
tapes = {'complete': {}, 'second': {}}
paired = {}
after_complete = False
with gzip.open(args.trace, 'rt') as raw:
    for line in raw:
        if line.startswith('LIVE_STREAM_ACCEPT 1 1037136 1'):
            after_complete = True
        if not after_complete:
            continue
        if line.startswith('LIVE_COMPLETE_OVERLAP '):
            _, complete_index, prepare_index = line.split()
            paired[int(complete_index)] = int(prepare_index)
        if not line.startswith(('LIVE_OVERLAP_BODY complete ', 'LIVE_OVERLAP_BODY second ')):
            continue
        prefix, source, name = line.rstrip('\n').split('\t')
        _, tape, index, function, began, ended, _, token, number = prefix.split()
        tapes[tape][int(index)] = dict(function=int(function), began=int(began), ended=int(ended),
                                      token=int(token), source=Path(source).name, line=int(number), name=name)

bodies = tapes['complete']
prepare = tapes['second']
assert bodies
active = []
for body in sorted(bodies.values(), key=lambda row: (row['began'], -row['ended'])):
    body['inclusive_ns'] = body['ended'] - body['began']
    body['exclusive_ns'] = body['inclusive_ns']
    while active and active[-1]['ended'] <= body['began']:
        active.pop()
    if active:
        assert body['ended'] <= active[-1]['ended'], (body, active[-1])
        active[-1]['exclusive_ns'] -= body['inclusive_ns']
    active.append(body)

def describe(row):
    return {key: value for key, value in row.items() if key not in ('began', 'ended')}

assert all(row['exclusive_ns'] >= 0 for row in bodies.values())
allocator_bodies = [row for row in bodies.values() if row['token'] in allocator_tokens]
assert len(allocator_bodies) == len(allocator_tokens)
top = sorted(bodies.values(), key=lambda row: -row['exclusive_ns'])[:20]
ready = [bodies[index] for index, peer in paired.items()
         if prepare[peer]['ended'] <= bodies[index]['began']]
ready.sort(key=lambda row: -row['exclusive_ns'])
args.output.write_text(json.dumps(dict(bodies=len(bodies),
                                      allocator_bodies=len(allocator_bodies),
                                      allocator_inclusive_ns=sum(row['inclusive_ns'] for row in allocator_bodies),
                                      largest_exclusive=[describe(row) for row in top],
                                      ready_in_prepare=len(ready),
                                      ready_exclusive_ns=sum(row['exclusive_ns'] for row in ready),
                                      largest_ready=[describe(row) for row in ready[:10]]),
                                 indent=2) + '\n')
