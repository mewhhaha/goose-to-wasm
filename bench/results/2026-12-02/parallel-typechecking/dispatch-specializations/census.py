#!/usr/bin/env python3
"""Locate repeated specialization allocations in the ordered shadow traces."""
from collections import defaultdict
from dataclasses import dataclass
import argparse
import gzip
import json
from pathlib import Path


@dataclass(frozen=True)
class Event:
    index: int
    parent: int
    category: int
    function: int
    bounds: tuple[int, ...]

    @property
    def begin(self):
        return self.bounds[::2]

    @property
    def end(self):
        return self.bounds[1::2]


def relative_tree(events, children, root, index):
    event = events[index]
    local = root.begin[0] <= event.function < root.end[0]
    shape = (
        event.category,
        event.function - root.begin[0] if local else None,
        tuple(low - origin for low, origin in zip(event.begin, root.begin)),
        tuple(high - origin for high, origin in zip(event.end, root.begin)),
    )
    return (shape, *(relative_tree(events, children, root, i) for i in children[index]))


def size(tree):
    return 1 + sum(size(child) for child in tree[1:])


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("shadow", type=Path)
args = parser.parse_args()
events = {role: {} for role in ("B", "P")}
children = {role: defaultdict(list) for role in events}
missing = {}
with gzip.open(args.shadow, "rt") as trace:
    for line in trace:
        if line.startswith("LIVE_PREP_SPEC_KEY "):
            index, template, arity, templates, bindings = map(int, line.split()[1:])
            assert index not in missing
            missing[index] = dict(template=template, arity=arity, prior_templates=templates,
                                  prior_bindings=bindings)
        if line.startswith(("LIVE_PREP_EVENT B ", "LIVE_PREP_EVENT P ")):
            _, role, *fields = line.split()
            index, parent, category, function, *bounds = map(int, fields)
            assert index not in events[role] and len(bounds) == 8
            events[role][index] = Event(index, parent, category, function, tuple(bounds))
            children[role][parent].append(index)

worker, = (event for event in events["B"].values()
           if event.category == 3 and event.function == 1303724)
predecessor, = (event for event in events["P"].values()
                if event.category == 3 and event.function == 1300615)
left = relative_tree(events["B"], children["B"], worker, worker.index)
right = relative_tree(events["P"], children["P"], predecessor, predecessor.index)
assert left == right
lo, hi = worker.begin[-1], worker.end[-1]
sort = {row: value for row, value in missing.items() if lo <= row < hi}
assert len(sort) == 28 and lo == 1819 and hi == 1851
print(json.dumps({
    "worker": {"event": worker.index, "function": worker.function,
               "specializations": [lo, hi]},
    "ordered": {"event": predecessor.index, "function": predecessor.function,
                "specializations": [predecessor.begin[-1], predecessor.end[-1]]},
    "relative_tree_events": size(left),
    "allocation_deltas": dict(zip(("nodes", "types", "tokens", "specializations"),
                                  (b - a for a, b in zip(worker.begin, worker.end)))),
    "unmapped_specializations": len(missing),
    "unmapped_before": sum(row < lo for row in missing),
    "unmapped_after": sum(row >= hi for row in missing),
    "unmapped_inside": sort,
}, indent=2))
