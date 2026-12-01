#!/usr/bin/env python3
"""Stage launch inputs for indexes rebuilt at ordered publication."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

first = source.index("static bool read_replica_plan(")
end = source.index("// A group of read-only copies", first)
plan = source[first:end]
needle = """            if (!array->region || meta->watch <= 0 || meta->width <= 0 ||"""
assert plan.count(needle) == 1
plan = plan.replace(needle, """            // Rebuilt indexes still provide the worker's launch inputs.
            // Their zero watch length controls packet encoding only.
            const int64_t rows = coordinator_rebuilds(a) ? array->len : meta->watch;
            if (!array->region || rows <= 0 || meta->width <= 0 ||""")
needle = """            size_t bytes = (size_t)meta->watch * (size_t)meta->width;"""
assert plan.count(needle) == 1
plan = plan.replace(needle, """            size_t bytes = (size_t)rows * (size_t)meta->width;""")
args.output.write_text(source[:first] + plan + source[end:])
