#!/usr/bin/env python3
"""Stage and compare fully relocated native checker append rows."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


point = "static bool plan_build_ids(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("project.c").read_text() + "\n" + point)
mark = "    return true;\n}\n\nstatic bool build_read_worker_row(int table"
replace(mark, """    if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_ROWS")) stage_allocation_projection();
""" + mark)
mark = "    compare_allocation_plan(p, c);"
replace(mark, mark + "\n    audit_allocation_projection(p, c);")
args.output.write_text(source)
