#!/usr/bin/env python3
"""Estimate disjoint duplicated bodies with a completed ordered or first-worker producer."""
import argparse
from bisect import bisect_right
from collections import defaultdict
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trace", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--first-body", type=int, default=1028193)
args = parser.parse_args()
windows = []
with gzip.open(args.trace, "rt") as trace:
    for line in trace:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "NATIVE_BODY_WINDOW":
            windows.append(defaultdict(list))
        elif fields[0] == "NATIVE_BODY_FRAME":
            side = fields[1]
            function, token, begin, end, bodies = map(int, fields[2:])
            if token >= 0 and end > begin and bodies > 0:
                windows[-1][side].append((function, token, begin, end, bodies))
assert len(windows) == 2, "use a single dual-checkpoint trace"

first, second = windows
adopted = [row for row in first["W"] if row[0] == args.first_body]
assert len(adopted) == 1
_, _, adopted_begin, adopted_end, _ = adopted[0]
producers = defaultdict(list)
for row in set(first["P"]) | set(second["P"]):
    producers[row[:2]].append(("coordinator", row[3]))
for row in first["W"]:
    if adopted_begin <= row[2] and row[3] <= adopted_end:
        producers[row[:2]].append(("first worker", row[3]))

candidates = []
for function, token, begin, end, bodies in second["W"]:
    matches = producers.get((function, token))
    if not matches:
        continue
    producer, ready = min(matches, key=lambda match: match[1])
    if ready < end:
        candidates.append(dict(function=function, token=token, begin_ns=begin, end_ns=end,
                               bodies=bodies, producer=producer, ready_ns=ready,
                               hypothetical_saved_ns=end - max(ready, begin)))

def select_disjoint(rows):
    ordered = sorted(rows, key=lambda row: (row["end_ns"], row["begin_ns"], row["function"]))
    ends = [row["end_ns"] for row in ordered]
    best = [(0, [])]
    for i, row in enumerate(ordered):
        compatible = bisect_right(ends, row["begin_ns"], hi=i)
        value, previous = best[compatible]
        take = value + row["hypothetical_saved_ns"]
        best.append((take, previous + [row]) if take > best[-1][0] else best[-1])
    return best[-1]

ready_rows = [row for row in candidates if row["ready_ns"] <= row["begin_ns"]]
report = {}
for label, rows in (("ready", ready_rows), ("with_waits", candidates)):
    upper, chosen = select_disjoint(rows)
    report[label] = dict(eligible=len(rows), hypothetical_saved_ns=upper,
                         included_bodies=sum(row["bodies"] for row in chosen), chosen=chosen)
args.output.write_text(json.dumps(report, indent=2) + "\n")
