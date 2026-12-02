#!/usr/bin/env python3
"""Merge the observed first-mirror ranges into a prefault hint."""
import argparse
import gzip
from pathlib import Path


def ranges(path):
    with gzip.open(path, "rt") as log:
        for line in log:
            if line.startswith("LIVE_FIRST_PLAN_RANGE "):
                _, low, high = line.split()
                low, high = int(low), int(high)
                assert 0 <= low < high and low % 4096 == high % 4096 == 0, line
                yield low, high


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", type=Path, nargs="+")
    args = parser.parse_args()
    merged = []
    for low, high in sorted(span for path in args.traces for span in ranges(path)):
        if merged and low <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], high)
        else:
            merged.append([low, high])
    assert merged, "No first mirror ranges were captured"
    for low, high in merged:
        print(low, high)
