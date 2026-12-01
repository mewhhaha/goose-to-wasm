#!/usr/bin/env python3
"""Compare matched typed-body spans and their prerequisites in both workers."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import statistics

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('output', type=Path)
p.add_argument('traces', type=Path, nargs='+')
args = p.parse_args()
domains = ('nodes', 'types', 'symbols', 'scopes', 'tokens', 'text', 'effects',
           'need_frames', 'specializations', 'bindings', 'operators', 'roots',
           'return_roots', 'variables', 'integers', 'binding_work', 'intervals',
           'syntax', 'environments', 'extras', 'need_edges', 'flow')
target_id = 446342


def inspect(path):
    tapes = {'complete': {}, 'second': {}}
    paired, spans, frames, lengths = {}, {}, {}, defaultdict(dict)
    roots, effects = defaultdict(list), defaultdict(list)
    after_complete = False
    with gzip.open(path, 'rt') as raw:
        for line in raw:
            if line.startswith('LIVE_STREAM_ACCEPT 1 1037136 1'):
                after_complete = True
            fields = line.split()
            if fields[:1] == ['LIVE_REVERSE_FRAME']:
                role, tag, node, *values = map(int, fields[1:])
                assert node == target_id
                assert (role, tag) not in frames
                frames[role, tag] = values
            if fields[:1] == ['LIVE_REVERSE_LENGTH']:
                role, tag, domain, length = map(int, fields[1:])
                lengths[role, tag][domains[domain]] = length
            if fields[:1] == ['LIVE_REVERSE_ROOT_LIST']:
                role, tag, key, size = map(int, fields[1:-1])
                roots[role, tag].append((key, size, fields[-1]))
            if fields[:1] == ['LIVE_REVERSE_EFFECT']:
                role, *effect = map(int, fields[1:])
                effects[role].append(effect)
            if not after_complete:
                continue
            if fields[:1] == ['LIVE_COMPLETE_OVERLAP']:
                _, first, second = fields
                paired[int(first)] = int(second)
            if fields[:1] == ['LIVE_REVERSE_BODY_SPAN']:
                _, role, index, *values = fields
                if role in tapes:
                    spans[role, int(index)] = dict(zip(domains, map(int, values)))
            if line.startswith(('LIVE_OVERLAP_BODY complete ', 'LIVE_OVERLAP_BODY second ')):
                prefix, file, name = line.rstrip('\n').split('\t')
                _, role, index, function, began, ended, dynamic, token, number = prefix.split()
                tapes[role][int(index)] = dict(index=int(index), function=int(function),
                                              began=int(began), ended=int(ended),
                                              dynamic=int(dynamic), token=int(token), name=name,
                                              source=Path(file).name, line=int(number))
    target = {}
    in_body = {}
    for role, tape in tapes.items():
        parent = next(row for row in tape.values() if row['function'] == target_id)
        target[role] = parent
        in_body[role] = {i: row for i, row in tape.items()
                         if row['began'] >= parent['began'] and row['ended'] <= parent['ended']}
    right = target['second']['index']
    left = target['complete']['index']
    assert paired[left] == right
    descendants = [(i, j) for i, j in paired.items() if i in in_body['complete'] and j in in_body['second']]
    complete, prepare = 1037136, 1028544
    first_difference = None
    for a, b in zip(in_body['complete'], in_body['second']):
        if paired.get(a) != b:
            first_difference = [tapes['complete'][a], tapes['second'][b]]
            break
    per_span_equal = []
    for a, b in descendants:
        if spans['complete', a] == spans['second', b]:
            t = tapes['complete'][a]
            per_span_equal.append(t | {'inclusive_ns': t['ended'] - t['began'],
                                       'spans':spans['complete', a]})
    per_span_equal.sort(key=lambda t: -t['inclusive_ns'])
    demand = frames[complete, 1][-1]
    sealed = frames[prepare, 2][-1]
    return dict(trace=path.name, lead_ns=demand-sealed,
                body_counts={role: len(in_body[role]) for role in tapes},
                matched_inside=len(descendants), same_span_inside=len(per_span_equal),
                first_mismatch=first_difference,
                same_entry_roots=roots[complete, 1] == roots[prepare, 1],
                entry_roots=roots[complete, 1],
                exact_effects=effects[complete] == effects[prepare], effects=len(effects[complete]),
                signatures={str(side): frames[side, 2][:-1] for side in (complete, prepare)},
                body_growth={role: spans[role, t['index']] for role, t in target.items()},
                largest_same_span=per_span_equal[:8])


samples = [inspect(path) for path in args.traces]
args.output.write_text(json.dumps(dict(samples=samples,
                                       median_lead_ns=statistics.median(s['lead_ns'] for s in samples)),
                                  indent=2) + '\n')
