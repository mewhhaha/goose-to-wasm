#!/usr/bin/env python3
"""Budget three later Blot2 handoffs using measured ready-group intervals."""
import argparse
import gzip
from itertools import combinations
import json
from pathlib import Path
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('trace', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()

with gzip.open(args.trace, 'rt') as source:
    report = json.load(source)
functions = {1028193: 'initOpen', 1037136: 'complete', 1034809: 'build'}
rows = []
for row in report['rows']:
    if (row['window'], row['mode'], row['kind']) != ('10092:10311:1038700', 'stream', 'wasm'):
        continue
    if row['round'] < 0:
        continue
    groups = sorted((group for group in row['ordered']['groups']['online']['100000']['largest']
                     if group['function'] in functions), key=lambda group: group['start'])
    assert all(a['end'] <= b['start'] for a, b in zip(groups, groups[1:]))
    rows.append((row['round'], groups))
assert len(rows) == 5


def schedule(groups, receipts, merge):
    best = (0, [])
    for count in range(1, len(groups) + 1):
        for choice in combinations(groups, count):
            saved = 0
            for row in choice:
                duration = row['end'] - row['start']
                if duration <= merge or row['completed'] + receipts > row['start'] - saved:
                    break
                saved += duration - merge
            else:
                if saved > best[0]:
                    best = (saved, [functions[row['function']] for row in choice])
    return best


scenarios = []
for receipt_ms in (2, 5, 10, 18.45):
    for merge_ms in (5, 10, 15):
        cases = []
        for index, groups in rows:
            saved, sequence = schedule(groups, round(receipt_ms * 1e6), round(merge_ms * 1e6))
            cases.append(dict(round=index, taken=sequence, gross_ms=saved / 1e6))
        middle = median(row['gross_ms'] for row in cases)
        scenarios.append(dict(receipt_ms=receipt_ms, merge_ms=merge_ms, gross_ms=middle,
                              minus_staging_ms=middle - 11.89, cases=cases))
args.output.write_text(json.dumps(scenarios, indent=2) + '\n')
