#!/usr/bin/env python3
"""Compare completed early body checks with real ordered body entries."""
from collections import Counter, defaultdict
from functools import cache
import gzip
import json
from pathlib import Path
import sys


def analyze(run):
    p, w = 0, 1
    nodes = run['base'][2]
    tokens = run['base'][3]
    demand = run['window'][2]
    if run['tapes'][1][6] or run['exit'] != [0, 0]:
        return {'worker_diagnostics': run['tapes'][1][6], 'worker_exit': run['exit']}
    row_maps = [{row[0]: row for row in tape} for tape in run['bodies']]
    children = [defaultdict(list), defaultdict(list)]
    for side, tape in enumerate(run['bodies']):
        stack = []
        for id, depth, fn, token, begin, end, key, key2 in tape:
            stack = stack[:depth]
            if stack:
                children[side][stack[-1]].append(id)
            stack.append(id)

    @cache
    def shape(side, id, loose):
        _, _, fn, token, begin, end, key, key2 = row_maps[side][id]
        if not end:
            return None
        if fn < nodes:
            identity = ('inherited', fn)
        elif key:
            identity = ('instance', key, key2)
        elif loose and 0 <= token < tokens:
            identity = ('source', token)
        else:
            return None
        nested = tuple(shape(side, child, loose) for child in children[side][id])
        if None in nested:
            return None
        return identity, nested

    result = {}
    ordered = [row for row in run['bodies'][p] if row[4] >= demand and row[5] > row[4]]
    for loose in (False, True):
        matches = defaultdict(list)
        for id, _, fn, token, begin, end, key, key2 in run['bodies'][w]:
            stamp = shape(w, id, loose)
            if stamp is not None:
                matches[stamp].append(end)
        serial_shape = {row[0]: shape(p, row[0], loose) for row in ordered}
        same = Counter(serial_shape.values())
        available = {id: matches[stamp][0] for id, stamp in serial_shape.items()
                     if stamp is not None and same[stamp] == len(matches[stamp]) == 1}
        estimates = {}
        for overhead in (0, 100000, 500000):
            saved = 0
            covered = demand
            selected = []
            for id, _, fn, token, begin, end, key, key2 in ordered:
                if id not in available or begin < covered or end - begin <= overhead:
                    continue
                ready = available[id]
                if ready > begin - saved:
                    continue
                covered = end
                saved += end - begin - overhead
                selected.append(dict(node=fn, token=token, duration_us=round((end-begin)/1e3, 3),
                                     lead_us=round((begin-ready)/1e3, 3)))
            estimates[str(overhead)] = dict(savings_ms=round(saved/1e6, 3), groups=len(selected),
                                            largest=sorted(selected, key=lambda x: -x['duration_us'])[:12])
        result['with_source_tokens' if loose else 'stable_identities'] = dict(
            matched=len(available), estimates=estimates)
    result['ordered_bodies'] = len(ordered)
    return result


def read_trace(path):
    runs = []
    with gzip.open(path, 'rt') as log:
        for line in log:
            if line.startswith('RUN '):
                _, cut, index = line.split()
                run = dict(cut=cut, round=int(index), bodies=[[], []], tapes=[[], []])
                runs.append(run)
            elif line.startswith('LIVE_ENGINE_LANE_BASE '):
                run['base'] = list(map(int, line.split()[1:]))
            elif line.startswith('LIVE_ENGINE_LANE_WINDOW '):
                run['window'] = list(map(int, line.split()[1:]))
            elif line.startswith('LIVE_ENGINE_LANE_TAPE '):
                side, *measurements = list(map(int, line.split()[1:]))
                run['tapes'][side] = [side, *measurements]
            elif line.startswith('LIVE_ENGINE_LANE_EXIT '):
                run['exit'] = list(map(int, line.split()[1:]))
            elif line.startswith('LIVE_ENGINE_LANE_BODY '):
                side, *body = list(map(int, line.split()[1:]))
                run['bodies'][side].append(body)
    return runs


results = []
for path in map(Path, sys.argv[1:]):
    for run in read_trace(path):
        if 'window' in run:
            results.append(dict(cut=run['cut'], target=run['base'][1], round=run['round'], **analyze(run)))
print(json.dumps(results, indent=2))
