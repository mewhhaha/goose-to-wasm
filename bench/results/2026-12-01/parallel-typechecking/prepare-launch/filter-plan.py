#!/usr/bin/env python3
"""Retain the independently staged tables in a measured launch plan."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("plan", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("tables", type=int, nargs="+")
args = parser.parse_args()

selected = set(args.tables)
found = set()
result = []
keep = False
for line in args.plan.read_text().splitlines(keepends=True):
    if line.startswith("T "):
        table = int(line.split()[1])
        keep = table in selected
        if keep:
            found.add(table)
    if keep:
        result.append(line)
assert selected == found
args.output.write_text("".join(result))
