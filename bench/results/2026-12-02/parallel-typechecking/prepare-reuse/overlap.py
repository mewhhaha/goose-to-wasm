#!/usr/bin/env python3
"""Find ready, disjoint repeats in the two early Blot2 workers."""
from collections import defaultdict
from dataclasses import dataclass, field
import gzip
import json
from pathlib import Path
from statistics import median
import sys


@dataclass
class Body:
    index: int
    node: int
    start: int
    end: int
    local: bool
    token: int
    line: int
    source: str
    name: str
    children: list = field(default_factory=list)

    @property
    def elapsed(self):
        return self.end - self.start

    @property
    def exclusive(self):
        return self.elapsed - sum(child.elapsed for child in self.children)


def read(path):
    tapes = defaultdict(dict)
    matches = {}
    active = False
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            if line.startswith('LIVE_STREAM_ACCEPT 1 1037136 1'):
                active = True
            if active and line.startswith('LIVE_OVERLAP_BODY '):
                prefix, source, name = line.rstrip('\n').split('\t')
                _, role, *fields = prefix.split()
                body = Body(*map(int, fields), source, name)
                assert body.index not in tapes[role]
                tapes[role][body.index] = body
            if active and line.startswith('LIVE_COMPLETE_OVERLAP '):
                _, earlier, later = line.split()
                assert int(later) not in matches
                matches[int(later)] = int(earlier)
    prepare, complete = tapes['second'], tapes['complete']
    assert prepare and complete and matches
    assert all(p in prepare and c in complete for p, c in matches.items())
    stack = []
    for body in sorted(prepare.values(), key=lambda row: (row.start, -row.end, row.index)):
        while stack and stack[-1].end <= body.start:
            stack.pop()
        if stack:
            assert body.end <= stack[-1].end
            stack[-1].children.append(body)
        stack.append(body)
    assert all(body.exclusive >= 0 for body in prepare.values())
    candidates = []
    for current, previous in matches.items():
        body, donor = prepare[current], complete[previous]
        if body.token < 0 or body.source == '-' or body.token != donor.token:
            continue
        candidates.append(dict(token=body.token, node=body.node, donor=donor.node,
                               name=body.name, line=body.line, source=body.source,
                               stable=not body.local and body.node == donor.node,
                               ready_ns=body.start - donor.end,
                               inclusive_ns=body.elapsed, exclusive_ns=body.exclusive,
                               start=body.start, end=body.end))
    ready = [row for row in candidates if row['ready_ns'] >= 0]
    return dict(trace=path.name, total_bodies=len(prepare), matched_bodies=len(matches),
                total_exclusive_ns=sum(body.exclusive for body in prepare.values()),
                ready_bodies=len(ready), ready_exclusive_ns=sum(row['exclusive_ns'] for row in ready),
                candidates=candidates)


def rank(samples):
    repeated = defaultdict(list)
    for sample in samples:
        for row in sample['candidates']:
            repeated[(row['token'], row['node'], row['donor'])].append(row)
    result = []
    for observations in repeated.values():
        if len(observations) != len(samples):
            continue
        row = dict(observations[0])
        row['min_lead_ms'] = min(entry['ready_ns'] for entry in observations) / 1e6
        row['median_ms'] = median(entry['inclusive_ns'] for entry in observations) / 1e6
        row['exclusive_ms'] = median(entry['exclusive_ns'] for entry in observations) / 1e6
        result.append(row)
    result.sort(key=lambda row: row['median_ms'], reverse=True)
    return result


samples = [read(Path(path)) for path in sys.argv[1:]]
candidates = rank(samples)
ready = [row for row in candidates if row['min_lead_ms'] >= 0]
print(json.dumps(dict(samples=[{key: value for key, value in sample.items() if key != 'candidates'}
                               for sample in samples], candidates=candidates,
                      stable_ready=[row for row in ready if row['stable']],
                      local_ready=[row for row in ready if not row['stable']]), indent=2))
