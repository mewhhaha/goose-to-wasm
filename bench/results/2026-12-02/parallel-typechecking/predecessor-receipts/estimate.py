#!/usr/bin/env python3
"""Measure distinct reusable body time across the live checker schedule."""
from collections import defaultdict
from dataclasses import dataclass, field
import argparse
import gzip
import json
from pathlib import Path


@dataclass
class Body:
    index: int
    node: int
    start: int
    end: int
    local: int
    token: int
    line: int
    source: str
    name: str
    children: list = field(default_factory=list)

    @property
    def elapsed(self):
        return self.end - self.start

    @property
    def own_time(self):
        return self.elapsed - sum(child.elapsed for child in self.children)


prefix = {
    "LIVE_PREDECESSOR_OVERLAP ": "predecessor",
    "LIVE_COMPILE_OVERLAP ": "compile",
    "LIVE_COMPLETE_OVERLAP ": "complete",
    "LIVE_OVERLAP_MATCH ": "first",
}


def read(path):
    tapes = defaultdict(dict)
    matches = defaultdict(list)
    active = False
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            if line.startswith("LIVE_STREAM_ACCEPT 1 1037136 1"):
                active = True
            if not active:
                continue
            if line.startswith("LIVE_OVERLAP_BODY "):
                head, source, name = line.rstrip("\n").split("\t")
                _, role, *fields = head.split()
                body = Body(*map(int, fields), source, name)
                assert body.index not in tapes[role]
                tapes[role][body.index] = body
            for tag, role in prefix.items():
                if line.startswith(tag):
                    previous, current = map(int, line[len(tag):].split())
                    matches[role].append((previous, current))

    prepare = tapes["second"]
    assert prepare and matches
    inputs = defaultdict(dict)
    all_bodies = set()
    for role, pairs in matches.items():
        for other, index in pairs:
            body, donor = prepare.get(index), tapes[role].get(other)
            if body is None or donor is None or body.token < 0 or body.token != donor.token or body.source == "-":
                continue
            assert role not in inputs[index]
            inputs[index][role] = donor
            all_bodies.add(index)

    roots = []
    stack = []
    for body in sorted(prepare.values(), key=lambda row: (row.start, -row.end, row.index)):
        while stack and stack[-1].end <= body.start:
            stack.pop()
        if stack:
            assert body.end <= stack[-1].end
            stack[-1].children.append(body)
        else:
            roots.append(body)
        stack.append(body)
    assert all(body.own_time >= 0 for body in prepare.values())

    def best_ready(body, choices, skipped):
        possible = [(donor.end, role, donor) for role, donor in inputs[body.index].items()
                    if role in choices and donor.end <= body.start - skipped]
        return min(possible) if possible else None

    def choice_time(choices, adjust):
        selected = []
        saved = 0

        def visit(body):
            nonlocal saved
            ready = best_ready(body, choices, saved if adjust else 0)
            if ready:
                _, role, donor = ready
                selected.append(dict(node=body.node, name=body.name, token=body.token,
                                     source=body.source, line=body.line, role=role, donor=donor.node,
                                     gross_ns=body.elapsed, lead_ns=body.start - donor.end))
                saved += body.elapsed
                return
            for child in body.children:
                visit(child)

        for root in roots:
            visit(root)
        return {"gross_ns": saved, "receipts": selected}

    by_role = {}
    ready_any = set()
    for role in prefix.values():
        ready = {i for i in all_bodies if best_ready(prepare[i], {role}, 0)}
        ready_any.update(ready)
        by_role[role] = dict(
            recorded_bodies=len(tapes[role]),
            matched=sum(role in inputs[i] for i in all_bodies),
            ready=len(ready),
            exclusive_ready_ns=sum(prepare[i].own_time for i in ready),
        )
    all_roles = set(prefix.values())
    return dict(
        trace=path.name, roles=by_role, receiver_bodies=len(prepare),
        receiver_ns=sum(body.elapsed for body in roots),
        ready_distinct=len(ready_any),
        exclusive_ready_ns=sum(prepare[i].own_time for i in ready_any),
        unadjusted=choice_time(all_roles, False),
        advancing_demand=choice_time(all_roles, True),
    )


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("logs", nargs="+", type=Path)
args = parser.parse_args()
print(json.dumps([read(path) for path in args.logs], indent=2))
