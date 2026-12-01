#!/usr/bin/env python3
"""Stage disjoint checker tables and indexes concurrently."""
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


replace("static int64_t (*state_projection_id)(int, int64_t);",
        "static _Thread_local int64_t (*state_projection_id)(int, int64_t);")
replace("static bool unresolved_relocation;", "static _Thread_local bool unresolved_relocation;")
point = "static void prepare_direct_rows(GRef p, GRef c) {"
code = Path(__file__).with_name("parallel-stage.c").read_text()
rows, indexes = code.split("/* Independent indexes */", 1)
replace(point, rows + "\n" + point)
start = source.index("    static const int extra[][2] = {", source.index(point))
end = source.index("    if (direct_rows[T_P_nodes].data)", start)
fragment = source[start:end]
assert "direct_stage_table(p, c, extra[i][0], extra[i][1], NULL)" in fragment
source = source[:start] + """    complete &= direct_stage_extra(p, c);
""" + source[end:]

point = "static void direct_build_indexes(GRef p, GRef c) {"
replace(point, indexes + "\n" + point)
start = source.index("    state_rebuild_name_index(state.rows[T_C_linked]", source.index(point))
end = source.index("    state_segment_row = NULL;", start)
fragment = source[start:end]
assert "state_rebuild_type_index" in fragment and "state_effect_index" in fragment
source = source[:start] + """    direct_rebuild_indexes(p, max, indexed);
""" + source[end:]
args.output.write_text(source)
