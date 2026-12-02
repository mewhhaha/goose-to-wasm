#!/usr/bin/env python3
"""Extend the first worker's keep ranges using an observer page census."""
import argparse
import gzip
import json
from itertools import groupby
from pathlib import Path


def intervals(pages):
    for _, run in groupby(enumerate(sorted(pages)), lambda item: item[1] - item[0]):
        data = [page for _, page in run]
        yield data[0], data[-1] + 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--granule", type=int, default=4)
    args = parser.parse_args()
    assert args.granule > 0

    tables = {}
    for line in args.plan.read_text().splitlines():
        kind, first, end = line.split()
        first, end = int(first), int(end)
        if kind == "T":
            tables[first] = table = dict(pages=end, keep=set(), writes=[], observed=set())
        else:
            assert 0 <= first < end <= table["pages"]
            if kind == "R":
                table["keep"].update(range(first, end))
            else:
                assert kind == "W"
                table["writes"].append((first, end))

    with gzip.open(args.trace, "rt") as trace:
        for line in trace:
            if not line.startswith("LIVE_MEMBER_ACCESS "):
                continue
            table, first, end = map(int, line.split()[1:])
            assert 0 <= first < end <= tables[table]["pages"]
            tables[table]["observed"].update(range(first, end))
    assert any(table["observed"] for table in tables.values())

    report = {}
    with args.output.open("w") as out:
        for id, table in tables.items():
            pages, keep, writes, observed = (table[key] for key in ("pages", "keep", "writes", "observed"))
            aligned = {neighbor for page in observed
                       for neighbor in range(page // args.granule * args.granule,
                                             min(pages, (page // args.granule + 1) * args.granule))}
            report[id] = dict(touched=len(observed), unplanned=len(observed - keep),
                              new_keep_pages=len(aligned - keep))
            print("T", id, pages, file=out)
            for first, end in intervals(aligned | keep):
                print("R", first, end, file=out)
            for first, end in writes:
                print("W", first, end, file=out)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
