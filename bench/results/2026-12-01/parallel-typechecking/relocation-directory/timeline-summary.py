#!/usr/bin/env python3
"""Measure serial Blot2 work enclosed by the three checkpoint boundaries."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('trace', type=Path)
p.add_argument('stats', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
stats = json.loads(args.stats.read_text())
functions = {item['id']: item for item in stats['function_names']}


@dataclass
class Body:
    node: int
    token: int
    start: int
    parent: int
    initial_nodes: int
    initial_specs: int
    end: int = 0
    children_ns: int = 0
    new_nodes: int = 0
    new_specs: int = 0

    @property
    def elapsed(self):
        return self.end - self.start

    @property
    def own_time(self):
        return self.elapsed - self.children_ns

    def summary(self):
        row = dict(function=functions.get(self.node, {}), node=self.node,
                   token=self.token, elapsed_ms=self.elapsed / 1e6,
                   exclusive_ms=self.own_time / 1e6, new_nodes=self.new_nodes,
                   new_specializations=self.new_specs)
        return row


bodies = []
stack = []
observed_calls = {}
with args.trace.open() as trace:
    for line in trace:
        stamp, tag, node, token, nodes, specializations = map(int, line.split())
        if tag == 1:
            parent = stack[-1] if stack else -1
            stack.append(len(bodies))
            bodies.append(Body(node, token, stamp, parent, nodes, specializations))
        elif tag == 2:
            index = stack.pop()
            body = bodies[index]
            assert node == body.node and token == body.token
            body.end = stamp
            body.new_nodes = nodes - body.initial_nodes
            body.new_specs = specializations - body.initial_specs
            if stack:
                bodies[stack[-1]].children_ns += body.elapsed
        elif tag in (101, 102):
            observed_calls.setdefault((nodes, node), stamp)
assert bodies and not stack
assert all(body.end >= body.start and body.own_time >= 0 for body in bodies)
checkpoint_ids = {'open': (1038202, 1028193), 'complete': (1038347, 1037136),
                  'prepare': (1035240, 1028544)}
checkpoints = {}
for key, (call, node) in checkpoint_ids.items():
    assert (call, node) in observed_calls, (key, call, node)
    matching = [body for body in bodies if body.node == node]
    assert len(matching) == 1, (key, len(matching))
    checkpoints[key] = matching[0]
assert checkpoints['open'].end < checkpoints['complete'].start
assert checkpoints['complete'].end < checkpoints['prepare'].start
launch = observed_calls[(9854, 660668)]
first_check = min(body.start for body in bodies)
last_check = max(body.end for body in bodies)
boundaries = (
    ('before_launch', first_check, launch),
    ('launch_to_open', launch, checkpoints['open'].start),
    ('between_open_and_complete', checkpoints['open'].end, checkpoints['complete'].start),
    ('between_complete_and_prepare', checkpoints['complete'].end, checkpoints['prepare'].start),
    ('after_prepare', checkpoints['prepare'].end, last_check),
)
windows = {}
for key, start, end in boundaries:
    assert start <= end
    contained = [body for body in bodies if start <= body.start <= body.end <= end]
    outer = [body for body in contained if body.parent < 0 or
             bodies[body.parent].start < start or bodies[body.parent].end > end]
    ranking = sorted(outer, key=lambda body: body.elapsed, reverse=True)
    windows[key] = {
        'elapsed_ms': (end - start) / 1e6,
        'body_entries': len(contained),
        'body_ms': sum(body.elapsed for body in outer) / 1e6,
        'largest_disjoint_subtrees': [body.summary() for body in ranking[:8]],
    }
result = {
    'function_entries': len(bodies),
    'pure_check_ms': (stats['typecheck_ns'] - stats['lifetime_ns']) / 1e6,
    'recorded_exclusive_ms': sum(body.own_time for body in bodies) / 1e6,
    'checkpoints': {key: body.summary() for key, body in checkpoints.items()},
    'windows': windows,
}
args.output.write_text(json.dumps(result, indent=2) + '\n')
