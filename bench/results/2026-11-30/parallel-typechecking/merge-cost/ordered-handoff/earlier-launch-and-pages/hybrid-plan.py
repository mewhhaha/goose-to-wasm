#!/usr/bin/env python3
"""Add the coordinator's dirty page intervals to a worker's read plan."""
import argparse
from collections import defaultdict
import gzip
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("plan", type=Path)
parser.add_argument("trace", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
writes = defaultdict(list)
with gzip.open(args.trace, "rt") as trace:
    for line in trace:
        if line.startswith("LIVE_ORDERED_WRITE "):
            table, first, end = map(int, line.split()[1:])
            writes[table].append((first, end))

with args.output.open("w") as out:
    for line in args.plan.read_text().splitlines():
        print(line, file=out)
        kind, a, b = line.split()
        if kind == "T":
            table, size = int(a), int(b)
            for first, end in writes[table]:
                if first < size:
                    print("W", first, min(end, size), file=out)
