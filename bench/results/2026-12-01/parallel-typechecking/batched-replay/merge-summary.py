#!/usr/bin/env python3
"""Summarize measured coordinator merge phases without counting workers twice."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median


def collect(trace):
    runs = defaultdict(list)
    arm, joins, phases = None, [], defaultdict(int)
    with gzip.open(trace, 'rt') as raw:
        for line in raw:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == 'RUN':
                if joins:
                    assert len(joins) == 3
                    runs[arm].append(joins)
                arm, joins = parts[1], []
            if parts[0] != 'LIVE_MERGE_PART':
                continue
            _, _, phase, field, duration = parts
            name = f'{phase}[{field}]' if field != '-1' else phase
            phases[name] += int(duration)
            if phase == 'close':
                joins.append(dict(phases))
                phases.clear()
    if joins:
        assert len(joins) == 3
        runs[arm].append(joins)
    assert not phases
    return runs


def summary(runs):
    output = {}
    for arm, series in runs.items():
        by_join = []
        for i in range(3):
            values = [joins[i] for joins in series]
            medians = {k: median(row.get(k, 0) for row in values) / 1e6
                       for k in set().union(*(row.keys() for row in values))}
            by_join.append(dict(wall_ms=median(sum(x.values()) for x in values) / 1e6,
                                phases_ms=dict(sorted(medians.items(), key=lambda row: (-row[1], row[0])))))
        totals = defaultdict(list)
        for joins in series:
            keys = set().union(*(row.keys() for row in joins))
            for key in keys:
                totals[key].append(sum(row.get(key, 0) for row in joins) / 1e6)
        across = dict(sorted(((k, median(v)) for k, v in totals.items()),
                             key=lambda row: (-row[1], row[0])))
        output[arm] = dict(runs=len(series),
                           total_ms=median(sum(sum(row.values()) for row in joins)
                                           for joins in series) / 1e6,
                           total_phases_ms=across, joins=by_join)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(summary(collect(args.trace)), indent=2) + '\n')


if __name__ == '__main__':
    main()
