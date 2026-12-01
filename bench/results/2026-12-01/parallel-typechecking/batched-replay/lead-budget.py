#!/usr/bin/env python3
"""Measure how much same-shape work becomes available with earlier publication."""
import argparse
from bisect import bisect_left, bisect_right
import json
from pathlib import Path
import runpy
from statistics import median


def collect(parser, trace):
    tapes, spans, matches = parser(trace)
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
        if [matches.get(index) for index in local] != incoming:
            continue
        if any(spans['complete', i] != spans['second', j] for i, j in zip(local, incoming, strict=True)):
            continue
        key = (a.node, a.file, a.name, a.line)
        result[key] = (a.enter, a.leave, a.enter - b.leave)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('traces', type=Path, nargs='+')
    args = parser.parse_args()
    existing = runpy.run_path(str(args.reader))
    traces = [collect(existing['parse'], trace) for trace in args.traces]
    rows = []
    for key in sorted(set.intersection(*(set(data) for data in traces))):
        intervals = [data[key] for data in traces]
        rows.append(dict(node=key[0], file=key[1], name=key[2], line=key[3], intervals=intervals,
                         median_ns=median(b - a for a, b, _ in intervals),
                         least_lead_ns=min(lead for _, _, lead in intervals)))
    result = []
    for lead_ms in (0, 1, 2, 4, 8, 16, 32, 64):
        ready = [row for row in rows if row['least_lead_ns'] >= -lead_ms * 1_000_000]
        total, chosen = existing['maximize_disjoint'](ready)
        for i in range(len(traces)):
            times = sorted(row['intervals'][i] for row in chosen)
            assert all(a[1] <= b[0] for a, b in zip(times, times[1:]))
        largest = sorted(chosen, key=lambda row: -row['median_ns'])[:6]
        result.append(dict(publication_earlier_ms=lead_ms, candidates=len(ready),
                           gross_disjoint_ms=total / 1e6,
                           largest=[{key: item[key] for key in
                                     ('node', 'file', 'name', 'median_ns', 'least_lead_ns')}
                                    for item in largest]))
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
