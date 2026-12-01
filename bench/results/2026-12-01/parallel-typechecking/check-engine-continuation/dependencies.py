#!/usr/bin/env python3
"""Find already checked callees of validateMemberRequirements in frozen IR."""
from array import array
import json
import mmap
from pathlib import Path
import sys


class Rows:
    def __init__(self, data, name, following):
        self.data = data
        start = b'],"' + name.encode() + b'":['
        at = data.find(start) + len(start)
        end = data.find(b'],"' + following.encode() + b'":[', at) if following else len(data) - 3
        self.offsets = array('Q')
        while at < end:
            self.offsets.append(at)
            at = data.find(b'}', at) + 2

    def __getitem__(self, index):
        start = self.offsets[index]
        return json.loads(self.data[start:self.data.find(b'}', start) + 1])


def callees(nodes, symbols, body):
    # The same syntax walk as check_body_callees. A nested function owns
    # its own body. Follow bound call symbols, including dispatch branches.
    pending = [body]
    visited = set()
    functions = set()
    while pending:
        node = pending.pop()
        if node < 0 or node in visited:
            continue
        visited.add(node)
        n = nodes[node]
        if node != body:
            pending.append(n['next'])
        if n['kind'] in (1, 3, 5, 7, 9, 43, 52):
            continue
        if n['kind'] == 20:
            if n['flags'] & 8589934592:
                arm = n['third']
                call_symbols = []
                while arm >= 0:
                    row = nodes[arm]
                    call_symbols.append(row['symbol'])
                    arm = row['next']
            else:
                call_symbols = [n['symbol']]
            for symbol in call_symbols:
                if symbol >= 0:
                    s = symbols[symbol]
                    if s['flags'] & 65 == 1 and s['node'] >= 0:
                        functions.add(s['node'])
        pending.extend(n[field] for field in ('first', 'left', 'right', 'third'))
    return functions


def closure(nodes, symbols, entry):
    pending = [entry]
    seen = set()
    direct = set()
    while pending:
        fn = pending.pop()
        if fn not in seen:
            seen.add(fn)
            root = nodes[fn]['right']
            if root >= 0:
                targets = callees(nodes, symbols, root)
                if fn == entry:
                    direct = targets
                pending.extend(targets - seen)
    return seen, direct


def read_trace(path):
    runs = []
    for line in path.read_text().splitlines():
        if line.startswith('RUN '):
            runs.append([])
        elif line.startswith('LIVE_ENGINE_TREE '):
            runs[-1].append(tuple(map(int, line.split()[1:])))
    return [sorted(run) for run in runs]


def interval(tree, fn):
    start = next(i for i, row in enumerate(tree) if row[2] == fn)
    depth = tree[start][1]
    end = next((i for i in range(start + 1, len(tree)) if tree[i][1] <= depth), len(tree))
    return start, tree[start:end]


def exclusive(events):
    children = {}
    totals = {}
    for event, depth, fn, parent, before, after, ns in reversed(events):
        totals[fn] = totals.get(fn, 0) + ns - children.pop(depth, 0)
        children[depth - 1] = children.get(depth - 1, 0) + ns
    return totals


ir, trace = map(Path, sys.argv[1:])
entry = 226773
with ir.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
    nodes = Rows(data, 'nodes', 'types')
    symbols = Rows(data, 'symbols', None)
    all_callees, direct_callees = closure(nodes, symbols, entry)
runs = read_trace(trace)
result = {}
for earlier in (229338, 1091573):
    dependencies = []
    for run in runs:
        start, events = interval(run, earlier)
        demand, _ = interval(run, entry)
        if start + len(events) > demand:
            raise ValueError(f'function {earlier} overlaps the ordered demand')
        cost = exclusive(events)
        shared = all_callees.intersection(cost)
        dependencies.append(dict(shared=len(shared), direct=len(direct_callees.intersection(cost)),
                                 exclusive_ms=round(sum(cost[fn] for fn in shared) / 1e6, 3)))
    result[earlier] = dependencies
windows = []
for run in runs:
    start, earlier_tree = interval(run, 229338)
    demand, _ = interval(run, entry)
    _, parent_tree = interval(run, 188378)
    direct_depth = parent_tree[0][1] + 1
    intervening = sum(row[-1] for row in run[start + len(earlier_tree):demand]
                      if row[1] == direct_depth)
    unattributed = parent_tree[0][-1] - sum(row[-1] for row in parent_tree[1:]
                                          if row[1] == direct_depth)
    windows.append(dict(earlier_ms=round(earlier_tree[0][-1] / 1e6, 3),
                        min_gap_ms=round(intervening / 1e6, 3),
                        max_gap_ms=round((intervening + unattributed) / 1e6, 3)))
print(json.dumps(dict(entry=entry, reachable=len(all_callees), direct=len(direct_callees),
                      earlier_groups=result, gaps_after_effect_headers=windows), indent=2))
