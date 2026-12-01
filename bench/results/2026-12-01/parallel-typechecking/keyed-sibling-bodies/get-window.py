#!/usr/bin/env python3
"""Measure disjoint ready checks inside the repeated packet-context decoder."""
import argparse
import json
from pathlib import Path
import runpy
from statistics import median


def collect(read, path):
    tapes, spans, matches = read(path)
    sender, receiver = tapes['complete'], tapes['second']
    root = next(receiver[i] for i in matches.values()
                if i in receiver and receiver[i].node == 325700)
    original = next(row for row in sender.values() if row.node == 325700)
    result = {}
    for here, there in matches.items():
        if here not in sender or there not in receiver:
            continue
        tx, rx = sender[here], receiver[there]
        if root.enter <= rx.enter <= rx.leave <= root.leave:
            key = (rx.node, rx.name, rx.token, tx.node, tx.token, rx.dynamic, tx.dynamic)
            assert key not in result
            result[key] = (rx.enter, rx.leave, rx.enter - tx.leave,
                           spans['second', there] == spans['complete', here])
    own = dict(trace=path.name, sender_ns=original.leave-original.enter,
               receiver_ns=root.leave-root.enter, head_start_ns=root.enter-original.enter,
               publication_late_ns=original.leave-root.enter)
    return own, result


def summarize(maximize, captures):
    candidates = []
    terms = [rows for _, rows in captures]
    for key in sorted(set.intersection(*(set(data) for data in terms))):
        receiver, name, r_token, sender, s_token, r_dynamic, s_dynamic = key
        intervals = [trace[key] for trace in terms]
        candidates.append(dict(receiver=receiver, name=name, receiver_token=r_token,
                               sender=sender, sender_token=s_token,
                               stable=receiver == sender and not r_dynamic and not s_dynamic,
                               intervals=intervals,
                               median_ns=median(end-start for start,end,_,_ in intervals),
                               earliest_lead_ns=min(lead for _,_,lead,_ in intervals),
                               equal_root_sizes=all(equal for _,_,_,equal in intervals)))
    overview = {}
    for binding in ('all', 'stable'):
        overview[binding] = {}
        for advance in (0, 1_500_000, 4_000_000):
            eligible = [row for row in candidates if row['earliest_lead_ns'] >= -advance and
                        (binding == 'all' or row['stable'])]
            total, chosen = maximize(eligible)
            for i in range(len(terms)):
                timeline = sorted((row['intervals'][i][:2] for row in chosen))
                assert all(a[1] <= b[0] for a, b in zip(timeline, timeline[1:]))
            overview[binding][advance] = dict(eligible=len(eligible), ceiling_ns=total,
                largest=sorted(chosen, key=lambda row: -row['median_ns'])[:8])
    return dict(decoder=[row for row,_ in captures], availability=overview)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('traces', type=Path, nargs='+')
    args = parser.parse_args()
    base = runpy.run_path(str(args.reader))
    captures = [collect(base['parse'], path) for path in args.traces]
    args.output.write_text(json.dumps(summarize(base['maximize_disjoint'], captures), indent=2) + '\n')


if __name__ == '__main__':
    main()
