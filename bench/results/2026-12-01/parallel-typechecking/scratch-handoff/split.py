#!/usr/bin/env python3
"""Try page-granular dirty tracking in the lease worker only."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

point = "static int64_t delta_begin_native(void *p, void *c, int64_t node, int64_t target) {"
assert source.count(point) == 1
source = source.replace(point, Path(__file__).with_name("split.c").read_text() + "\n" + point)
point = "        map_worker_delta_tails();\n        delta_clear = open("
assert source.count(point) == 1
source = source.replace(point, """        map_worker_delta_tails();
        split_delta_worker_pages();
        delta_clear = open(""")
args.output.write_text(source)
