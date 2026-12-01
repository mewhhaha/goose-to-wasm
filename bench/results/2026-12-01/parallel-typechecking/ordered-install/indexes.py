#!/usr/bin/env python3
"""Rebuild indexes from the staged direct-worker tables."""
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


# Reuse index builders once their inputs have been staged.
start = "    int64_t cap = state.before[T_C_name_table].len;"
at = source.index(start, source.index("static void state_name_index(void)"))
source = source[:at] + """    state_rebuild_name_index(linked, max, prior.len);
}

static void state_rebuild_name_index(StateRows linked, int64_t max, int64_t prior_count) {
    int64_t count = linked.len;
""" + source[at:]
replace("static void state_name_index(void) {",
        "static void state_rebuild_name_index(StateRows, int64_t, int64_t);\n\n"
        "static void state_name_index(void) {")
replace("for (int64_t i = extend ? prior.len : 0; i < count; i++) {",
        "for (int64_t i = extend ? prior_count : 0; i < count; i++) {")

start = "static void state_type_index(DeltaProgram *p) {"
replace(start + """
    const StateRows types = state_view(T_P_types);
    int64_t cap = state.before[T_P_type_buckets].len;
    SPARSE_REQUIRE(cap > 0);

""", start + "\n")
replace("    SPARSE_REQUIRE(count <= types.len);",
        """    state_rebuild_type_index(p, count);
}

static void state_rebuild_type_index(DeltaProgram *p, int64_t count) {
    const StateRows types = state_view(T_P_types);
    int64_t cap = state.before[T_P_type_buckets].len;
    SPARSE_REQUIRE(cap > 0 && count <= types.len);""")
replace(start, "static void state_rebuild_type_index(DeltaProgram *, int64_t);\n\n" + start)
replace("    LiveAppends work_bindings = live_appends(T_C_bindings);",
        "    LiveAppends work_bindings = worker ? live_appends(T_C_bindings) : (LiveAppends){0};")
replace("static void state_spec_index(void) {\n    state_rehash_specializations();",
        """static void state_rebuild_spec_index(void);

static void state_spec_index(void) {
    state_rehash_specializations();
    state_rebuild_spec_index();
}

static void state_rebuild_spec_index(void) {""")
point = "static void compare_direct_rows(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("indexes.c").read_text() + "\n" + point)
point = "            prepare_direct_rows(p, c);"
replace(point, "            {\n                prepare_direct_rows(p, c);\n                direct_build_indexes(p, c);\n            }")
args.output.write_text(source)
