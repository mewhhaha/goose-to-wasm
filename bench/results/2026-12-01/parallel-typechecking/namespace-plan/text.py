#!/usr/bin/env python3
"""Stage and compare complete text, token and identifier suffix state."""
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
    "plan_domains[] = {O_NODES, O_TYPES, O_SYMBOLS, O_SCOPES, O_TOKENS, O_SPECS};",
    "plan_domains[] = {O_NODES, O_TYPES, O_SYMBOLS, O_SCOPES, O_TOKENS, O_SPECS, O_TEXT};",
)
point = "static bool plan_build_ids(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("text.c").read_text() + "\n" + point)
point = '    if (getenv("GOOSE_NATIVE_ALLOC_INTERN_ROWS")) refine_type_symbol_rows(p, c);'
replace(point, point + "\n    if (getenv(\"GOOSE_NATIVE_ALLOC_PROJECT_TEXT\")) pair_build_text(p, c);")
point = "    if (build_node_base) stage_node_patches(p, c);"
replace(point, point + "\n    if (getenv(\"GOOSE_NATIVE_ALLOC_PROJECT_TEXT\")) stage_text_projection(p, c);")
point = "    audit_node_patches(p, c);"
replace(point, point + "\n    audit_text_projection(p, c);")
args.output.write_text(source)
