#!/usr/bin/env python3
"""Identify checkModule's divergent nested checks and existing reuse."""
import argparse
import json
from pathlib import Path
import runpy
from statistics import median


def subtree(tape, root):
    return sorted((body for body in tape.values()
                   if root.enter <= body.enter and body.leave <= root.leave),
                  key=lambda body: body.enter)


def children(rows):
    by_parent = {row.index: [] for row in rows}
    stack = []
    for row in rows:
        while stack and stack[-1].leave < row.enter:
            stack.pop()
        if stack:
            by_parent[stack[-1].index].append(row.index)
        stack.append(row)
    return by_parent


def difference(tapes, mappings, caller, peer, caller_root, peer_root):
    left = subtree(tapes[caller], caller_root)
    right = subtree(tapes[peer], peer_root)
    right_by_index = {row.index: row for row in right}
    children_left = children(left)
    unmatched = [row for row in left if mappings.get(row.index) not in right_by_index]
    result = []
    for row in unmatched:
        container = [item for item in left if row.index in children_left[item.index]]
        assert len(container) == 1
        other = tapes[peer].get(mappings.get(row.index))
        result.append(dict(node=row.node, name=row.name, source=row.file,
                           duration_ns=row.leave - row.enter,
                           parent=container[0].name, peer_checked_outside=other is not None))
    return len(left), result


def trace(read, path, selected):
    tapes, _, mappings = read(path)
    receiver = tapes['complete']
    sender = tapes['second']
    root = next(row for row in receiver.values() if row.node == 446287)
    peer = sender[mappings[root.index]]
    callers, received = difference(tapes, mappings, 'complete', 'second', root, peer)
    producers, produced = difference(tapes, {v: k for k, v in mappings.items()},
                                     'second', 'complete', peer, root)
    existing = [row for row in subtree(receiver, root) if row.node in selected]
    for i, body in enumerate(existing[1:], 1):
        assert existing[i - 1].leave <= body.enter
    canonical = next(row for row in existing if row.node == 441229)
    checked = root.leave - root.enter
    reused = sum(row.leave - row.enter for row in existing)
    return dict(trace=path.name, sender_ns=peer.leave-peer.enter, receiver_ns=checked,
                lead_ns=root.enter-peer.leave, receiver_calls=callers, sender_calls=producers,
                receiver_only=received, sender_only=produced,
                canonical_ns=canonical.leave-canonical.enter,
                selected_coverage_ns=reused, uncovered_ns=checked-reused,
                selected=[(row.node, row.name, row.leave-row.enter) for row in existing])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('selected', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('traces', type=Path, nargs='+')
    args = parser.parse_args()
    read = runpy.run_path(str(args.reader))['parse']
    selected = set(map(int, args.selected.read_text().split()))
    rows = [trace(read, path, selected) for path in args.traces]
    reports = dict(runs=rows, medians={key: median(row[key] for row in rows)
                                      for key in ('sender_ns','receiver_ns','lead_ns',
                                                  'canonical_ns','selected_coverage_ns','uncovered_ns')})
    args.output.write_text(json.dumps(reports, indent=2) + '\n')


if __name__ == '__main__':
    main()
