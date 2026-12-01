#!/usr/bin/env python3
"""Measure the ready Blot2 work excluded by body-shape constraints."""
import argparse
from bisect import bisect_left, bisect_right
import json
from pathlib import Path
import runpy
from statistics import median


def classify(parse, trace):
    tapes, spans, matches = parse(trace)
    ordered = {tape: sorted(rows.values(), key=lambda row: row.enter) for tape, rows in tapes.items()}
    begins = {tape: [row.enter for row in rows] for tape, rows in ordered.items()}

    def descendants(tape, root):
        starts = begins[tape]
        rows = ordered[tape][bisect_left(starts, root.enter):bisect_right(starts, root.leave)]
        return [row.index for row in rows if row.leave <= root.leave]

    result = {}
    for here, peer in matches.items():
        a = tapes['complete'][here]
        b = tapes['second'][peer]
        local, incoming = descendants('complete', a), descendants('second', b)
        mapped = [matches.get(index) for index in local]
        order = mapped == incoming
        root_domains = [i for i, (x, y) in enumerate(zip(spans['complete', here],
                                                       spans['second', peer], strict=True)) if x != y]
        subtree_domains = set()
        for i in local:
            j = matches.get(i)
            if j in incoming:
                subtree_domains.update(d for d, (x, y) in enumerate(zip(
                    spans['complete', i], spans['second', j], strict=True)) if x != y)
        if order:
            shape = 'same_order' if subtree_domains else 'strict'
        elif len(mapped) == len(incoming) and set(mapped) == set(incoming):
            shape = 'reordered'
        else:
            shape = 'different_calls'
        key = (a.node, a.file, a.name, a.line, a.token)
        assert key not in result
        result[key] = dict(interval=(a.enter, a.leave, a.enter - b.leave), shape=shape,
                           root_domains=root_domains, subtree_domains=sorted(subtree_domains),
                           caller_body_count=len(local), producer_body_count=len(incoming))
    return result


def limit(maximize, rows, accepted, advance):
    eligible = [row for row in rows if set(row['shapes']) <= accepted and
                row['least_lead_ns'] >= -advance * 1_000_000]
    gross, picked = maximize(eligible)
    for i in range(len(rows[0]['intervals'])):
        times = sorted(row['intervals'][i] for row in picked)
        assert all(a[1] <= b[0] for a, b in zip(times, times[1:]))
    top = sorted(picked, key=lambda row: -row['median_ns'])[:8]
    return dict(eligible=len(eligible), chosen=len(picked), disjoint_ms=gross / 1e6,
                largest=[{key: value for key, value in row.items() if key != 'intervals'}
                         for row in top])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('traces', type=Path, nargs='+')
    args = parser.parse_args()
    existing = runpy.run_path(str(args.reader))
    traces = [classify(existing['parse'], trace) for trace in args.traces]
    rows = []
    for key in sorted(set.intersection(*(set(data) for data in traces))):
        variants = [trace[key] for trace in traces]
        intervals = [v['interval'] for v in variants]
        rows.append(dict(node=key[0], file=key[1], name=key[2], line=key[3], token=key[4],
                         intervals=intervals, median_ns=median(b - a for a, b, _ in intervals),
                         least_lead_ns=min(lead for _, _, lead in intervals),
                         shapes=sorted(set(v['shape'] for v in variants)),
                         root_domains=sorted(set().union(*(v['root_domains'] for v in variants))),
                         subtree_domains=sorted(set().union(*(v['subtree_domains'] for v in variants))),
                         caller_counts=[v['caller_body_count'] for v in variants],
                         producer_counts=[v['producer_body_count'] for v in variants]))
    cases = {
        'strict': {'strict'},
        'same_order': {'strict', 'same_order'},
        'same_bodies': {'strict', 'same_order', 'reordered'},
        'any_matching_root': {'strict', 'same_order', 'reordered', 'different_calls'},
    }
    result = {advance: {case: limit(existing['maximize_disjoint'], rows, accepted, advance)
                        for case, accepted in cases.items()} for advance in (0, 4, 8, 16, 32)}
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
