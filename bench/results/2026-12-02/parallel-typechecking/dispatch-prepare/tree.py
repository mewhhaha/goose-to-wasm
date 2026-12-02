#!/usr/bin/env python3
"""Attribute exact-output serial body traces to the dispatch call tree."""
from collections import defaultdict
from dataclasses import dataclass, field
import gzip
import json
from pathlib import Path
from statistics import median
import sys


@dataclass
class Body:
    node: int
    start: int
    base_nodes: int
    base_specs: int
    children: list = field(default_factory=list)
    calls: list = field(default_factory=list)
    end: int = 0
    nodes: int = 0
    specs: int = 0

    @property
    def elapsed(self):
        return self.end - self.start

    @property
    def exclusive(self):
        return self.elapsed - sum(child.elapsed for child in self.children)


def read(path):
    stack = []
    order = []
    calls = {}
    with gzip.open(path, 'rt') as trace:
        for line in trace:
            stamp, tag, node, token, nodes, specs = map(int, line.split())
            if tag == 1:
                body = Body(node, stamp, nodes, specs)
                if stack:
                    stack[-1].children.append(body)
                stack.append(body)
                order.append(body)
            elif tag == 2:
                body = stack.pop()
                assert node == body.node
                body.end, body.nodes, body.specs = stamp, nodes - body.base_nodes, specs - body.base_specs
            elif tag in (101, 102):
                calls[(nodes, node)] = stamp
                if stack:
                    stack[-1].calls.append((node, nodes, stamp, tag))
    assert not stack and all(body.exclusive >= 0 for body in order)
    root, = (body for body in order if body.node == 1038112)
    assert (1038670, 1038112) in calls
    return root, order, calls


paths = [Path(arg) for arg in sys.argv[2:]]
names = {r['id']: r for r in json.loads(Path(sys.argv[1]).read_text())['function_names']}
samples = [read(path) for path in paths]
ids = defaultdict(list)

def collect(body, parents):
    path = (*parents, body.node)
    ids[path].append(body)
    siblings = defaultdict(int)
    for child in body.children:
        number = siblings[child.node]
        siblings[child.node] += 1
        collect(child, (*path, number))

for root, _, _ in samples:
    collect(root, ())
assert all(len(points) == len(samples) for points in ids.values()), sorted(set(map(len, ids.values())))
launches = (9603, 9854, 635492, 1038202, 1038347, 1038519)
starts = []
for _, _, calls in samples:
    by_site = defaultdict(list)
    for (site, _), stamp in calls.items():
        by_site[site].append(stamp)
    starts.append(by_site)
rows = []
for path, entries in ids.items():
    node = path[-1]
    ref = entries[0]
    row = {**names.get(node, {}), 'path': path, 'node': node, 'nodes': ref.nodes, 'specs': ref.specs,
           'ms': median(b.elapsed for b in entries) / 1e6,
           'exclusive_ms': median(b.exclusive for b in entries) / 1e6,
           'first_calls': [call for target, call, _, status in ref.calls if status == 101],
           'parents': [names.get(x, {}).get('name', str(x)) for x in path[:-1:2]]}
    for launch in launches:
        elapsed = []
        for body, by_site in zip(entries, starts):
            found = [stamp for stamp in by_site[launch] if stamp < body.start]
            if found:
                elapsed.append(body.start - max(found))
        if len(elapsed) == len(samples):
            row[f'lead_{launch}'] = median(elapsed) / 1e6
    rows.append(row)

print(json.dumps({'samples': [str(path) for path in paths],
                  'bodies': sorted(rows, key=lambda row: row['ms'], reverse=True)}, indent=2))
