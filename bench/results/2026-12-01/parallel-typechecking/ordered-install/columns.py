#!/usr/bin/env python3
"""Stage retained token columns and verify the rebuilt effect keys."""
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


point = "static bool direct_stage_names(GRef p, GRef c, int64_t *max) {"
replace(point, Path(__file__).with_name("columns.c").read_text() + "\n" + point)
point = "    direct_program.P_ident_count = build_text.count;"
replace(point, point + "\n    ok &= direct_stage_columns(p, c);")
point = "        direct_discard_table(table);\n    }\n    direct_rows_staged = false;"
replace(point, "        if (table == T_C_effect_table) compare_direct_effect_keys(p, c, trial, current);\n" + point)
args.output.write_text(source)
