#!/usr/bin/env python3
"""Find completed worker subtrees in the order the coordinator needs them."""

from collections import defaultdict
from functools import cache
import gzip
import json
from pathlib import Path
import sys


def analyze(path):
    events = {'B': {}, 'S': {}}
    bodies = {'B': {}, 'S': {}}
    children = {'B': defaultdict(list), 'S': defaultdict(list)}
    with gzip.open(path, 'rt') as trace:
        for line in trace:
            if line.startswith('LIVE_PREP_AT_DEMAND '):
                start, end, inherited = map(int, line.split()[1:])
            if line.startswith('LIVE_PREP_EVENT '):
                _, side, *args = line.split()
                eid, parent, category, function, *cursors = map(int, args)
                widths = tuple(b - a for a, b in zip(cursors[::2], cursors[1::2]))
                events[side][eid] = (category, function, widths)
                children[side][parent].append(eid)
            if line.startswith('LIVE_OVERLAP_BODY prepare-live-'):
                fields, source, name = line.rstrip('\n').split('\t')
                _, mode, *args = fields.split()
                side = 'B' if mode.endswith('worker') else 'S'
                eid, function, begin, finish, local, token, line_no = map(int, args)
                bodies[side][eid] = (begin, finish, token, name)

    @cache
    def shape(side, eid):
        category, function, widths = events[side][eid]
        if function < inherited:
            origin = function
        elif eid in bodies[side]:
            origin = ('token', bodies[side][eid][2])
        else:
            origin = None
        return (category, origin, widths, tuple(shape(side, child) for child in children[side][eid]))

    worker_shapes = defaultdict(list)
    for eid in bodies['B']:
        worker_shapes[shape('B', eid)].append(eid)

    ordered_shapes = defaultdict(list)
    for eid in bodies['S']:
        ordered_shapes[shape('S', eid)].append(eid)

    matches = {}
    for key, ordered in ordered_shapes.items():
        worker = worker_shapes[key]
        if len(ordered) == len(worker) == 1:
            matches[ordered[0]] = worker[0]

    def disjoint(advance):
        selected = []
        removed = 0
        covered = start
        for eid, (begin, finish, token, name) in sorted(
                bodies['S'].items(), key=lambda item: (item[1][0], -item[1][1])):
            if eid not in matches or begin < covered:
                continue
            worker = matches[eid]
            ready = bodies['B'][worker][1]
            if ready > begin - (removed if advance else 0):
                continue
            covered = finish
            removed += finish - begin
            selected.append(dict(fn=events['S'][eid][1], token=token, name=name,
                                 duration_us=round((finish-begin)/1000, 3),
                                 lead_us=round((begin-ready)/1000, 3)))
        return sorted(selected, key=lambda match: -match['duration_us'])

    gross = disjoint(False)
    adjusted = disjoint(True)
    return dict(trace=path.name, ordered_ms=round((end-start)/1e6, 3),
                ordered_bodies=len(bodies['S']), completed_worker_bodies=len(bodies['B']),
                unique_shapes=len(matches),
                gross_us=round(sum(x['duration_us'] for x in gross), 3),
                advanced_us=round(sum(x['duration_us'] for x in adjusted), 3),
                gross=gross, advanced=adjusted)


if __name__ == '__main__':
    print(json.dumps([analyze(Path(name)) for name in sys.argv[1:]], indent=2))
