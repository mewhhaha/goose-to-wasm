#!/usr/bin/env python3
"""Find the time in checked callee bodies inside the ordered checkEngineBody."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
import sys


trace, stats = map(Path, sys.argv[1:])
names = {row['id']: row for row in json.loads(stats.read_text())['function_names']}
forests = []
for line in trace.read_text().splitlines():
    if line.startswith('RUN '):
        forests.append([])
    if line.startswith('LIVE_ENGINE_TREE '):
        forests[-1].append(tuple(map(int, line.split()[1:])))
functions = defaultdict(list)
levels = defaultdict(list)
sizes = []
for events in forests:
    tree = sorted(events)
    if not tree or tree[0][2] != 635069:
        raise ValueError('missing checkEngineBody root')
    children = defaultdict(list)
    stack = []
    sizes.append(len(tree))
    for event, depth, fn, parent, old_specs, new_specs, ns in tree:
        stack = stack[:depth]
        if stack:
            children[stack[-1]].append(ns)
        stack.append(event)
    per_fn = defaultdict(list)
    for event, depth, fn, parent, old_specs, new_specs, ns in tree:
        exclusive_ns = ns - sum(children[event])
        per_fn[fn].append((ns, exclusive_ns, new_specs - old_specs))
    for fn, body in per_fn.items():
        functions[fn].append(tuple(sum(col) for col in zip(*body)))
    for event, depth, fn, parent, old_specs, new_specs, ns in tree:
        if depth <= 3:
            levels[fn].append((depth, ns, ns - sum(children[event]), new_specs - old_specs))


def describe(fn):
    info = names.get(fn, {})
    path = info.get('source', '')
    return dict(function=fn, name=info.get('name'), line=info.get('line'),
                path=path.partition('/compiler-goose/')[2] or path)


def millis(ns):
    return round(ns / 1e6, 3)


priority = sorted(functions, key=lambda fn: -median(row[1] for row in functions[fn]))
out = dict(
    events=sizes,
    top_exclusive=[
        dict(**describe(fn), inclusive_ms=millis(median(r[0] for r in functions[fn])),
             exclusive_ms=millis(median(r[1] for r in functions[fn])),
             associated_specializations=int(median(r[2] for r in functions[fn])))
        for fn in priority[:25]
    ],
    leading_levels=[
        dict(**describe(fn), depth=median(r[0] for r in body),
             inclusive_ms=millis(median(r[1] for r in body)),
             exclusive_ms=millis(median(r[2] for r in body)),
             associated_specializations=median(r[3] for r in body))
        for fn, body in levels.items()
    ],
)
print(json.dumps(out, indent=2))
