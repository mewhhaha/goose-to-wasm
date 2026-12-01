#!/usr/bin/env python3
"""Combine access traces recorded from the same checker launch layout."""
import argparse
import gzip
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
parser.add_argument("traces", type=Path, nargs="+")
args = parser.parse_args()


def geometry(path):
    sizes = {}
    with gzip.open(path, "rt") as trace:
        for line in trace:
            if line.startswith("LIVE_DUAL_ACCESS_TABLE "):
                stage, table, pages = map(int, line.split()[1:])
                key = (stage, table)
                assert key not in sizes or sizes[key] == pages
                sizes[key] = pages
    assert sizes and set(stage for stage, _ in sizes) == {0, 1}
    return sizes


reference = geometry(args.traces[0])
assert all(geometry(path) == reference for path in args.traces[1:])
with args.output.open("wb") as target:
    for trace in args.traces:
        target.write(trace.read_bytes())
