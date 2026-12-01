#!/usr/bin/env python3
"""Stage node patches and text/token suffixes without copying their prefixes."""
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


point = "static uint8_t *state_row(int table, int64_t index, int64_t width) {"
replace(point, """static const uint8_t *(*state_segment_row)(int, int64_t, int64_t);
static int64_t state_segment_nodes;

""" + point + """
    if (state_segment_row) {
        const uint8_t *row = state_segment_row(table, index, width);
        if (row) return (uint8_t *)row;
    }""")
replace("    SPARSE_REQUIRE(lists.len <= nodes.len);",
        "    SPARSE_REQUIRE(lists.len <= (state_segment_row ? state_segment_nodes : nodes.len));")
replace("        if (cell32(list, 16) <= 16 || (cell64(nodes.data + (size_t)fn * 64, 8) & 256)) continue;",
        """        if (cell32(list, 16) <= 16) continue;
        const uint8_t *node = state_segment_row ? state_row(T_P_nodes, fn, 64) :
                                                 nodes.data + (size_t)fn * 64;
        if (cell64(node, 8) & 256) continue;""")
point = "static void prepare_direct_rows(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("segments.c").read_text() + "\n" + point)
point = "    bool complete = staged_patches && direct_nodes_complete;"
replace(point, """    direct_segments_active = getenv("GOOSE_NATIVE_DIRECT_SEGMENTS") &&
                             getenv("GOOSE_NATIVE_DIRECT_INSTALL") &&
                             !getenv("GOOSE_NATIVE_DIRECT_INVENTORY");
    bool complete = staged_patches && direct_nodes_complete;
    if (direct_segments_active) complete &= direct_prepare_segments(p, c);""")
point = "        if (!direct_stage_table(p, c, build_projection[i].table, build_projection[i].domain, &projected[i]))"
replace(point, "        if (direct_segments_active && build_projection[i].table == T_P_nodes) continue;\n" + point)
replace("""    bool ok = direct_stage_supplied(p, c, T_P_text, &build_text.text) &&
              direct_stage_supplied(p, c, T_P_tokens, &build_text.tokens);""",
        """    bool ok = direct_segments_active ? direct_segments_valid :
              direct_stage_supplied(p, c, T_P_text, &build_text.text) &&
              direct_stage_supplied(p, c, T_P_tokens, &build_text.tokens);""")
replace("        !direct_rows[T_P_node_extras].data || !direct_rows[T_P_nodes].data) {",
        "        !direct_rows[T_P_node_extras].data || (!direct_segments_active && !direct_rows[T_P_nodes].data)) {")
point = "    memcpy(state.rows, direct_rows, sizeof direct_rows);"
replace(point, point + """
    if (direct_segments_active) {
        state_segment_row = direct_read_segment_row;
        state_segment_nodes = projected[0].end;
    }""")
replace("    state_effect_index(&direct_checker);\n    memcpy(direct_rows",
        "    state_effect_index(&direct_checker);\n    state_segment_row = NULL;\n    memcpy(direct_rows")
replace("""        if (direct_rows[table].data) continue;
        DeltaTable info;""",
        """        if (direct_rows[table].data || (direct_segments_active &&
            (table == T_P_nodes || table == T_P_text || table == T_P_tokens))) continue;
        DeltaTable info;""")
replace("""    const StateRows nodes = direct_rows[T_P_nodes];
    if (target < 0 || target >= nodes.len ||
        !(cell64(nodes.data + (size_t)target * 64, 8) & 256)) return false;""",
        """    const StateRows nodes = direct_rows[T_P_nodes];
    const uint8_t *node = direct_segments_active ? direct_read_segment_row(T_P_nodes, target, 64) :
                         target >= 0 && target < nodes.len ? nodes.data + (size_t)target * 64 : NULL;
    if (!node || !(cell64(node, 8) & 256)) return false;""")
replace("    size_t written = 0;\n    for (int table = 0; table < DELTA_TABLES; ++table) {",
        """    size_t written = direct_segments_active ? direct_publish_segments(p, c) : 0;
    for (int table = 0; table < DELTA_TABLES; ++table) {""")
args.output.write_text(source)
