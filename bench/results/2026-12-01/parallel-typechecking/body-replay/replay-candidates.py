#!/usr/bin/env python3
"""Find ready checker subtrees with matching body order and allocation counts."""
import argparse
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
import gzip
import json
from pathlib import Path
from statistics import median


@dataclass(frozen=True)
class Body:
    index: int
    node: int
    enter: int
    leave: int
    dynamic: int
    token: int
    line: int
    file: str
    name: str


def parse(path):
    tapes = {'complete': {}, 'second': {}}
    spans, matches = {}, {}
    after_complete = False
    with gzip.open(path, 'rt') as trace:
        for line in trace:
            if line.startswith('LIVE_STREAM_ACCEPT 1 1037136 1'):
                after_complete = True
            if not after_complete:
                continue
            if line.startswith('LIVE_COMPLETE_OVERLAP '):
                _, a, b = line.split()
                matches[int(a)] = int(b)
            elif line.startswith(('LIVE_OVERLAP_BODY complete ', 'LIVE_OVERLAP_BODY second ')):
                prefix, file, name = line.rstrip('\n').split('\t')
                _, tape, *parts = prefix.split()
                body = Body(*map(int, parts), Path(file).name, name)
                tapes[tape][body.index] = body
            elif line.startswith('LIVE_REVERSE_BODY_SPAN '):
                _, tape, index, *counts = line.split()
                if tape in tapes:
                    spans[tape, int(index)] = tuple(map(int, counts))
    return tapes, spans, matches


def scan(path):
    tapes, spans, matches = parse(path)
    ordered = {tape: sorted(rows.values(), key=lambda row: row.enter) for tape, rows in tapes.items()}
    begins = {tape: [row.enter for row in rows] for tape, rows in ordered.items()}

    def descendants(tape, root):
        starts = begins[tape]
        rows = ordered[tape][bisect_left(starts, root.enter):bisect_right(starts, root.leave)]
        return [row.index for row in rows if row.leave <= root.leave]

    result = {}
    ready = 0
    for target, source in matches.items():
        a = tapes['complete'][target]
        b = tapes['second'][source]
        if b.leave > a.enter:
            continue
        ready += 1
        left = descendants('complete', a)
        right = descendants('second', b)
        if [matches.get(i) for i in left] != right:
            continue
        if any(spans['complete', i] != spans['second', j] for i, j in zip(left, right, strict=True)):
            continue
        # The source body appears once per allocation key. Distinguish all
        # incarnations observed in this run with the complete ownership ID.
        key = (a.node, a.file, a.name, a.line, a.token)
        assert key not in result
        result[key] = (a.enter, a.leave, a.enter - b.leave, len(left))
    return ready, result


def maximize_disjoint(candidates):
    rows = sorted(candidates, key=lambda row: row['intervals'][0][1])
    ends = [row['intervals'][0][1] for row in rows]
    choices = [(0, [])]
    for i, row in enumerate(rows):
        prev = bisect_right(ends, row['intervals'][0][0], 0, i)
        score, picked = choices[prev]
        selected = (score + row['median_ns'], picked + [row])
        choices.append(max(selected, choices[-1], key=lambda choice: choice[0]))
    return choices[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('traces', type=Path, nargs='+')
    args = parser.parse_args()
    traces = [scan(trace) for trace in args.traces]
    common = set.intersection(*(set(data) for _, data in traces))
    candidates = []
    for key in common:
        intervals = [data[key] for _, data in traces]
        node, file, name, line, token = key
        candidates.append(dict(node=node, file=file, name=name, line=line, token=token,
                               intervals=intervals, median_ns=median(b - a for a, b, _, _ in intervals),
                               least_lead_ns=min(lead for _, _, lead, _ in intervals)))
    # Confirm that disjointness in trace 1 survives all observed schedules.
    gross, selected = maximize_disjoint(candidates)
    for i in range(len(traces)):
        times = sorted(row['intervals'][i] for row in selected)
        assert all(a[1] <= b[0] for a, b in zip(times, times[1:]))
    selected.sort(key=lambda row: (-row['median_ns'], row['node']))
    result = dict(ready=[n for n, _ in traces], compatible=[len(data) for _, data in traces],
                  common=len(candidates), disjoint=len(selected), disjoint_gross_ns=gross,
                  disjoint_gross_without_canonical_ns=sum(row['median_ns'] for row in selected
                                                         if row['node'] != 441229),
                  largest=selected[:20])
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
