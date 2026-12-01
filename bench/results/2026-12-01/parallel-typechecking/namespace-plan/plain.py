#!/usr/bin/env python3
"""Stage more append tables through the existing native row relocator."""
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


point = "static int64_t live_node_id(int domain, int64_t id) {"
replace(point, """static int64_t (*state_projection_id)(int, int64_t);

""" + point + """
    if (state_projection_id) return state_projection_id(domain, id);""")
point = "static bool plan_build_ids(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("plain.c").read_text() + "\n" + point)
point = '    if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_TEXT")) stage_text_projection(p, c);'
replace(point, point + """
    if (plan_domain_count == DELTA_COUNT(plan_domains)) stage_plain_projections();""")
point = "    audit_text_projection(p, c);"
replace(point, point + "\n    audit_plain_projections(p, c);")
args.output.write_text(source)
