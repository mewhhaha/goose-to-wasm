#!/usr/bin/env python3
"""Build a keep-page plan for inherited checker ranges using separate access traces."""
import argparse
from collections import defaultdict
import gzip
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("plan", type=Path)
parser.add_argument("trace", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--group", type=int, required=True)
parser.add_argument("--omit-touched", action="store_true")
args = parser.parse_args()
assert args.group >= 4 and args.group & (args.group - 1) == 0

sizes = {}
worker = {}
for line in args.plan.read_text().splitlines():
    kind, a, b = line.split()
    a, b = int(a), int(b)
    if kind == "T":
        table = a
        sizes[table] = b
        worker[table] = set()
    else:
        assert kind == "R"
        worker[table].update(range(a & ~3, min(sizes[table], (b + 3) & ~3)))

dirty = defaultdict(set)
with gzip.open(args.trace, "rt") as trace:
    for line in trace:
        if line.startswith("LIVE_ORDERED_WRITE "):
            table, first, end = map(int, line.split()[1:])
            if table in sizes:
                dirty[table].update(range(first, end))

omitted_pages = avoided_writes = 0
with args.output.open("w") as out:
    for table, size in sizes.items():
        omitted = set()
        for first in range(0, size - args.group + 1, args.group):
            block = set(range(first, first + args.group))
            if block.isdisjoint(worker[table]) and not block.isdisjoint(dirty[table]):
                omitted.update(block)
        if args.omit_touched and table == 4:
            first = min(worker[table]) & ~3
            omitted.update(range(first, first + 4))
        if not omitted:
            continue
        omitted_pages += len(omitted)
        avoided_writes += len(omitted & dirty[table])
        print("T", table, size, file=out)
        first = 0
        while first < size:
            end = first + 1
            keep = first not in omitted
            while end < size and (end not in omitted) == keep:
                end += 1
            if keep:
                print("R", first, end, file=out)
            first = end
assert omitted_pages and avoided_writes
print(omitted_pages, avoided_writes)
