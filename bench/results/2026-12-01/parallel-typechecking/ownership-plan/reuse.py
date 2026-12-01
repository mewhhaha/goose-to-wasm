#!/usr/bin/env python3
"""Propose node aliases by walking already checked destinations at demand."""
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


replace(
    """static bool plan_build_ids(GRef p, GRef c) {""",
    """static bool refine_allocation_nodes(GRef p, GRef c);

static bool plan_build_ids(GRef p, GRef c) {""",
)
replace(
    """    free(prior);
    free(worker);
    fprintf(stderr, "LIVE_BUILD_ALLOC_EVENTS""",
    """    free(prior);
    free(worker);
    if (getenv("GOOSE_NATIVE_ALLOC_REUSE") && build_compare_appends)
        refine_allocation_nodes(p, c);
    fprintf(stderr, "LIVE_BUILD_ALLOC_EVENTS""",
)
point = "static int compare_append_node(const BuildNodePair *pair) {"
replace(point, Path(__file__).with_name("reuse.c").read_text() + "\n" + point)
args.output.write_text(source)
