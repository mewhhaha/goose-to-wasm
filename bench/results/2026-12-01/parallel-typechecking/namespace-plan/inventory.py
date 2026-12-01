#!/usr/bin/env python3
"""Measure every append domain against the early worker's ownership spans."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

point = "static const int plan_domains[] = {O_NODES, O_TYPES, O_SYMBOLS, O_SCOPES, O_TOKENS, O_SPECS, O_TEXT};"
assert source.count(point) == 1
source = source.replace(point, """static const int plan_domains[] = {
    O_NODES, O_TYPES, O_SYMBOLS, O_SCOPES, O_TOKENS, O_SPECS, O_TEXT,
    O_EFFECTS, O_FRAMES, O_BINDINGS, O_OPERATIONS, O_ROOTS, O_RETURNS,
    O_VARIABLES, O_INTEGER, O_BINDING_WORK, O_INTERVAL, O_SYNTAX, O_ENVS, O_EXTRAS, O_EDGES,
};
static size_t plan_domain_count = 7;""")
mark = "static bool plan_build_ids(GRef p, GRef c) {"
assert source.count(mark) == 1
source = source.replace("DELTA_COUNT(plan_domains)", "plan_domain_count")
source = source.replace(mark, mark + """
    if (getenv("GOOSE_NATIVE_ALLOC_ALL_DOMAINS"))
        plan_domain_count = DELTA_COUNT(plan_domains);""")
args.output.write_text(source)
