#!/usr/bin/env python3
"""Find disjoint reachable checker work and bound what a batch could save."""
from collections import Counter
from dataclasses import dataclass
import gzip
import json
from pathlib import Path
from statistics import median
import sys


@dataclass(frozen=True)
class Body:
    index: int
    parent: int
    function: int
    token: int
    start: int
    finish: int
    active: int
    specs: int
    types: int
    effects: int
    nodes: int
    symbols: int
    add_specs: int
    add_types: int
    add_effects: int
    add_nodes: int
    add_symbols: int
    diagnostics: int
    warnings: int

    @property
    def duration(self):
        return self.finish - self.start


def read_runs(path):
    runs = []
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            if line.startswith('RUN '):
                runs.append([])
            elif line.startswith('LIVE_CHECK_BATCH_BODY '):
                body = Body(*map(int, line.split()[1:]))
                assert body.index == len(runs[-1])
                runs[-1].append(body)
    return runs


def analyze(bodies, launch=177):
    first_entry = Counter(body.function for body in bodies)
    cut = next(body for body in bodies if body.function == launch)
    candidates = [b for b in bodies if b.start >= cut.start and b.finish <= cut.finish and b.function < cut.nodes and
                  first_entry[b.function] == 1 and not (b.diagnostics or b.warnings)]
    buckets = {}
    for name, eligible in (
        ('inherited', candidates),
        ('no_new_specs', [b for b in candidates if not b.add_specs]),
        ('no_new_types_or_specs', [b for b in candidates if not (b.add_specs or b.add_types)]),
        ('no_new_types_specs_or_effects', [b for b in candidates if not (b.add_specs or b.add_types or b.add_effects)]),
    ):
        selected = []
        until = 0
        for body in eligible:
            if body.start >= until:
                selected.append(body)
                until = body.finish
        largest = sorted(selected, key=lambda b: -b.duration)[:128]
        at_least_100_us = [b for b in selected if b.duration >= 100_000]
        buckets[name] = dict(count=len(selected), total_ns=sum(b.duration for b in selected),
                             median_ns=median(b.duration for b in selected) if selected else None,
                             large_count=len(at_least_100_us), large_ns=sum(b.duration for b in at_least_100_us),
                             largest=[dict(fn=b.function, token=b.token, duration_ns=b.duration,
                                           lead_ns=b.start-cut.start, nodes=b.add_nodes, symbols=b.add_symbols,
                                           parent=bodies[b.parent].function if b.parent >= 0 else None)
                                      for b in largest])
    return dict(events=len(bodies), cut=cut.function, inherited_nodes=cut.nodes,
                inherited_types=cut.types, inherited_symbols=cut.symbols,
                traced_ns=sum(b.duration for b in bodies if b.parent < 0), **buckets)


if __name__ == '__main__':
    launch = int(sys.argv[2]) if len(sys.argv) > 2 else 177
    print(json.dumps([analyze(run, launch) for run in read_runs(Path(sys.argv[1]))], indent=2))
