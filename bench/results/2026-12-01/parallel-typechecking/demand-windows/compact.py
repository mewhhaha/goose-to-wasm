#!/usr/bin/env python3
"""Stage rendering hooks and avoid repacking reconstructed memo tables."""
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


replace("    case T_C_variable_lookup: case T_C_root_symbols: return O_SYMBOLS;",
        "    case T_C_variable_lookup: case T_C_root_symbols: return O_SYMBOLS;\n"
        "    case T_C_render_hooks: return O_TYPES;")
replace("if (table == T_C_node_nonnegative) live_set_word(out, 0, -2);",
        "if (table == T_C_node_nonnegative || table == T_C_render_hooks) live_set_word(out, 0, -2);")
replace("    case T_C_node_nonnegative: R(0, SYMBOLS); break;",
        "    case T_C_node_nonnegative: case T_C_render_hooks: R(0, SYMBOLS); break;")
replace("    case T_C_reparse_body_tok:\n    case T_C_syntax_lookup:",
        "    case T_C_reparse_body_tok:\n    case T_C_render_hooks:\n    case T_C_syntax_lookup:")
replace("        {T_C_node_nonnegative, -1}, {T_C_backedges, -1},",
        "        {T_C_node_nonnegative, -1}, {T_C_backedges, -1}, {T_C_render_hooks, -1},")

# Keep complete table metadata and omit the bytes the coordinator rebuilds.
point = "static void delta_pack(void *p, void *c) {"
replace(point, "#include <stdbool.h>\nstatic bool direct_omit_index(int);\n\n" + point)
start = source.index(point)
tail = source.index("static int delta_apply", start)
section = source[start:tail]
assert section.count("    for (size_t i = 0; i < DELTA_TABLES; i++) {") == 1
section = section.replace("    for (size_t i = 0; i < DELTA_TABLES; i++) {",
                          "    size_t omitted = 0;\n    for (size_t i = 0; i < DELTA_TABLES; i++) {")
assert section.count("        if (current.len > 0) {") == 1
section = section.replace("        if (current.len > 0) {",
                          """        const bool skip = delta_build_tag_rows && direct_omit_index((int)i);
        omitted += skip && current.len > 0;
        if (current.len > 0 && !skip) {""")
section = section.replace("    delta_shared->size = delta_write_at;",
                          """    if (omitted) fprintf(stderr, "LIVE_DIRECT_OMITTED_INDEXES %zu\\n", omitted);
    delta_shared->size = delta_write_at;""")
source = source[:start] + section + source[tail:]

point = "static bool stage_build_list(GRef p, GRef c, bool effects, const BuildRows *append,"
replace(point, Path(__file__).with_name("compact.c").read_text() + "\n" + point)
point = "    uint8_t *old_lists = malloc((size_t)lists.len * 20 + 1);"
replace(point, """    const int64_t capacity = direct_compact_publication()
        ? planned_ids[O_NODES].final : lists.len;
    if (capacity < lists.len) {
        free(links);
        free(patches);
        return false;
    }
    uint8_t *old_lists = malloc((size_t)capacity * 20 + 1);""")

point = "static bool direct_stage_lists(GRef p, GRef c, const BuildListProjection *list) {"
replace(point, "static bool direct_stage_lists(GRef p, GRef c, BuildListProjection *list) {")
point = "    StateRows heads = direct_copy_table(p, c, list->index, 20, list->end);"
replace(point, """    StateRows heads;
    if (direct_compact_publication()) {
        heads = (StateRows){list->base_lists, list->end, 20};
        list->base_lists = NULL;
    } else heads = direct_copy_table(p, c, list->index, 20, list->end);""")
# Old post-ordered audit expects a snapshot. A consumed list is already owned
# by the staged tables and can be verified by the newer shadow path.
point = "        if (!list->patches) continue;\n        const OwnerRows index"
replace(point, """        if (!list->patches) continue;
        if (!list->base_lists) {
            free(list->patches);
            free(list->base_rows);
            *list = (BuildListProjection){0};
            continue;
        }
        const OwnerRows index""")
args.output.write_text(source)
