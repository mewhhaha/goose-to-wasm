#!/usr/bin/env python3
"""Stage and compare complete effect and return-root list tables."""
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


point = "    {O_EDGES, T_C_need_edges, 24, 24},"
replace(point, point + "\n    {O_ROOTS, T_C_roots, 16, 16},")
point = "static void audit_plain_projections(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("lists.c").read_text() + "\n" + point +
        "\n    audit_build_lists(p, c);")
point = "    if (plan_domain_count == DELTA_COUNT(plan_domains)) stage_plain_projections(p, c);"
replace(point, point + "\n    stage_build_lists(p, c);")
args.output.write_text(source)
