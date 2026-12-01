#!/usr/bin/env python3
"""Relocate complete type and symbol keys before assigning new IDs."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


point = "static bool plan_build_ids(GRef p, GRef c) {"
assert source.count(point) == 1
source = source.replace(point, Path(__file__).with_name("rows.c").read_text() + "\n" + point)
mark = '        refine_allocation_nodes(p, c);'
assert source.count(mark) == 1
source = source.replace(mark, mark + """
    if (getenv("GOOSE_NATIVE_ALLOC_INTERN_ROWS")) refine_type_symbol_rows(p, c);""")
args.output.write_text(source)
