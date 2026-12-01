#!/usr/bin/env python3
"""Find the bodies that wrote the old-version expressions in a prefix trial."""
import argparse
from collections import defaultdict
import gzip
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("log", type=Path)
parser.add_argument("plan", type=Path)
args = parser.parse_args()

mismatches = set()
writers = defaultdict(set)
with gzip.open(args.log, "rt") as trace:
    for line in trace:
        if line.startswith("LIVE_PREP_ROOT_COHORT 34 "):
            row = line.split()
            if row[2] == row[3] and int(row[2]) < 1000000:
                mismatches.add(int(row[2]))
        elif line.startswith("LIVE_PREP_ROOT W 1 old_write "):
            row = line.split()
            writers[int(row[6])].add(int(row[5]))

assert len(mismatches) == 174 and mismatches <= writers.keys()
functions = sorted({fn for node in mismatches for fn in writers[node]})
assert functions and functions[0] >= 0
args.plan.write_text(str(len(functions)) + "\n" + "\n".join(map(str, functions)) + "\n")
print(f"{len(mismatches)} expressions, {len(functions)} checking bodies")
