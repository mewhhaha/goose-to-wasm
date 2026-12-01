#!/usr/bin/env python3
"""Measure disjoint traced subtrees that did not create specializations."""
import gzip
import json
from pathlib import Path
from statistics import median
import sys


runs = []
with gzip.open(Path(sys.argv[1]), 'rt') as trace:
    for line in trace:
        if line.startswith('RUN '):
            runs.append([])
        elif line.startswith('LIVE_ENGINE_TREE '):
            runs[-1].append(tuple(map(int, line.split()[1:])))

summary = []
for events in runs:
    tree = sorted(events)
    assert tree and tree[0][:3] == (0, 0, 635069)
    ancestor_creates_specialization = []
    durations = []
    for _, depth, _, _, before, after, duration in tree:
        assert depth <= len(ancestor_creates_specialization)
        del ancestor_creates_specialization[depth:]
        creates_specialization = before != after
        if not creates_specialization and all(ancestor_creates_specialization):
            durations.append(duration)
        ancestor_creates_specialization.append(creates_specialization)
    large = [duration for duration in durations if duration >= 100_000]
    summary.append(dict(root_ns=tree[0][-1], subtrees=len(durations),
                        total_ns=sum(durations), median_ns=median(durations),
                        subtrees_at_least_100_us=len(large), large_total_ns=sum(large)))
print(json.dumps(summary, indent=2))
