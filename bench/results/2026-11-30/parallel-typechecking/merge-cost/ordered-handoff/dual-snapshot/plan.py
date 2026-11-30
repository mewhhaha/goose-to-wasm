#!/usr/bin/env python3
"""Build a guarded launch image from both workers' independently recorded accesses."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trace", type=Path)
parser.add_argument("source", type=Path)
parser.add_argument("directory", type=Path)
parser.add_argument("--dirty-minimum", type=int, default=64)
args = parser.parse_args()
args.directory.mkdir(parents=True, exist_ok=True)

names = {int(number): name for name, number in re.findall(
    r"^#define (T_[CP]_\w+) (\d+)$", args.source.read_text(), re.M)}
required = {"T_P_nodes", "T_P_types", "T_P_symbols"}
access = [defaultdict(set), defaultdict(set)]
dirty = defaultdict(set)
sizes = [{}, {}]

with gzip.open(args.trace, "rt") as trace:
    for line in trace:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "LIVE_DUAL_ACCESS":
            stage, table, first, last, _ = map(int, fields[1:])
            access[stage][table].update(range(first, last))
        elif fields[0] == "LIVE_DUAL_ACCESS_TABLE":
            stage, table, pages = map(int, fields[1:])
            sizes[stage][table] = pages
        elif fields[0] == "LIVE_ORDERED_WRITE":
            table, first, last = map(int, fields[1:])
            dirty[table].update(range(first, last))

assert sizes[0] and sizes[0] == sizes[1] and any(dirty.values())


def intervals(pages):
    first = previous = None
    for page in sorted(pages):
        if previous is None or page != previous + 1:
            if previous is not None:
                yield first, previous + 1
            first = page
        previous = page
    if previous is not None:
        yield first, previous + 1


records = []
with (args.directory / "shared.txt").open("w") as shared, \
     (args.directory / "hybrid.txt").open("w") as hybrid, \
     (args.directory / "missing.txt").open("w") as missing:
    for table, count in sorted(sizes[0].items()):
        name = names[table]
        w0, w1 = access[0][table], access[1][table]
        keep = w0 | w1
        assert all(0 <= page < count for page in keep)
        writes = {page for page in dirty[table] if page < count}
        if len(writes) < args.dirty_minimum and name not in required:
            continue
        records.append(dict(name=name, table=table, pages=count, first=len(w0),
                            second=len(w1), common=len(w0 & w1), copied=len(keep),
                            ordered_writes=len(writes), overlapping_writes=len(writes & keep)))
        intentionally_missing = keep
        if name == "T_P_nodes":
            # Remove a whole write-tracking granule that the first worker used.
            page = min(w0) & ~3
            intentionally_missing = keep - set(range(page, page + 4))
        for output, pages in ((shared, keep), (hybrid, keep), (missing, intentionally_missing)):
            print("T", table, count, file=output)
            for first, last in intervals(pages):
                print("R", first, last, file=output)
        for first, last in intervals(writes):
            print("W", first, last, file=hybrid)

fields = ("pages", "first", "second", "common", "copied", "ordered_writes", "overlapping_writes")
totals = {field: sum(row[field] for row in records) for field in fields}
(args.directory / "plan.json").write_text(json.dumps(dict(tables=records, totals=totals), indent=2) + "\n")
print(totals)
