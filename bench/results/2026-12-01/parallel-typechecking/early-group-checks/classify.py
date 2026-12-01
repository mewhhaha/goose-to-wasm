#!/usr/bin/env python3
"""Find dependencies that cross a live checker body's allocation boundary."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import runpy


@dataclass
class Body:
    event: int
    function: int
    token: int
    frame: int
    parent: int
    begin: int
    end: int
    first_node: int
    end_node: int


def read(path):
    bodies, calls, needs = {}, [], []
    with path.open() as trace:
        for line in trace:
            kind, *data = line.split()
            nums = list(map(int, data))
            if kind == 'BASE':
                base = nums
            elif kind == 'BODY':
                body = Body(*nums)
                assert body.event not in bodies
                bodies[body.event] = body
            elif kind == 'CALL':
                calls.append(nums)
            elif kind == 'NEED':
                needs.append(nums)
            else:
                raise ValueError(f'unknown row kind {kind}')
    return base, bodies, calls, needs


def partition(tape, root, names):
    base, bodies, calls, needs = tape
    root = bodies[root]
    frames, children, by_fn = {}, defaultdict(list), defaultdict(list)
    for body in bodies.values():
        if body.frame < 0:
            continue
        assert body.frame not in frames
        frames[body.frame] = body
        children[body.parent].append(body.frame)
        by_fn[body.function].append(body)

    def members(frame):
        group = [frame]
        for current in group:
            group.extend(children[current])
        return set(group)

    def ancestors(frame):
        result = set()
        while frame in frames:
            result.add(frames[frame].function)
            frame = frames[frame].parent
        return result

    def coverage(group):
        root = frames[group]
        inside = members(group)
        active = ancestors(root.parent)
        local = {frames[f].function for f in inside}

        def classify(target):
            if target in local:
                return 'within'
            if target in active:
                return 'active_ancestor'
            if any(body.end <= root.begin for body in by_fn[target]):
                return 'earlier_body'
            if target < base[0]:
                return 'launch_prefix'
            if target < root.first_node:
                return 'earlier_dynamic_unrecorded'
            return 'dynamic_without_body'

        counts = defaultdict(Counter)
        targets = defaultdict(set)
        for _, _, target, _, frame, _ in calls:
            if frame in inside:
                kind = classify(target)
                counts[kind]['calls'] += 1
                targets[kind].add(target)
        for target, _, frame in needs:
            if frame in inside:
                kind = classify(target)
                counts[kind]['need_edges'] += 1
                targets[kind].add(target)
        summaries = {key: dict(totals, targets=len(targets[key]))
                     for key, totals in sorted(counts.items())}
        event = names.get(root.event)
        return dict(event=root.event, function=root.function, token=root.token, frame=group,
                    name=event.name if event else None, line=event.line if event else None,
                    file=event.file if event else None,
                    check_ns=root.end-root.begin, frames=len(inside),
                    node_growth=root.end_node-root.first_node, categories=summaries,
                    earlier_targets=sorted(targets['earlier_body']),
                    active_targets=sorted(targets['active_ancestor']),
                    missing_body_targets=sorted(targets['dynamic_without_body']))

    return dict(root=coverage(root.frame), child_groups=[
        coverage(frame) for frame in sorted(children[root.frame],
                                           key=lambda frame: frames[frame].begin)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('log', type=Path)
    parser.add_argument('tape_prefix', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    traces, _, matches = runpy.run_path(str(args.reader))['parse'](args.log)
    by_stage = {}
    for role, checkpoint in [('complete', 1037136), ('second', 1028544)]:
        path = Path(f'{args.tape_prefix}.{checkpoint}.tsv')
        tape = read(path)
        # Match the recorder to the worker identified by the final join.
        root, = [event for event, body in tape[1].items() if body.function == 450332]
        assert root in (matches if role == 'complete' else matches.values())
        for event, body in tape[1].items():
            saved = traces[role][event]
            assert (body.function, body.token, body.begin, body.end) == (
                    saved.node, saved.token, saved.enter, saved.leave)
        by_stage[role] = partition(tape, root, traces[role])
    assert matches[by_stage['complete']['root']['event']] == by_stage['second']['root']['event']
    paired = {receiver: donor for donor, receiver in matches.items()}
    for group in [by_stage['second']['root'], *by_stage['second']['child_groups']]:
        receiver = traces['second'][group['event']]
        donor = traces['complete'][paired[receiver.index]]

        def enclosed(role, root):
            return {i for i, body in traces[role].items()
                    if root.enter <= body.enter and body.leave <= root.leave}

        donor_bodies = enclosed('complete', donor)
        receiver_bodies = enclosed('second', receiver)
        outside = sorted(i for i in receiver_bodies if paired.get(i) not in donor_bodies)
        group['coverage'] = dict(donor_bodies=len(donor_bodies), receiver_bodies=len(receiver_bodies),
                                 receiver_events_without_donor=outside)
    args.output.write_text(json.dumps(by_stage, indent=2) + '\n')


if __name__ == '__main__':
    main()
