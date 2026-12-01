#!/usr/bin/env python3
"""Stage and publish checker rows without making a full prefix copy."""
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


point = "static bool direct_rows_staged, direct_rows_complete;"
replace(point, Path(__file__).with_name("rows.c").read_text() + "\n" + point)

old = """    StateRows out = direct_copy_table(p, c, table, width, end);
    if (!out.data) return false;
    direct_rows[table] = out;"""
replace(old, """    const bool patchwise = direct_patchwise_table(table);
    if (patchwise && !direct_begin_patches(table, prior, end, width)) return false;
    StateRows out = patchwise ? (StateRows){direct_patches[table].suffix.data, end, (int64_t)width}
                              : direct_copy_table(p, c, table, width, end);
    if (!out.data) return false;
    if (!patchwise) direct_rows[table] = out;
    const int64_t storage_start = patchwise ? prior.len : 0;""")
start = source.index("static bool direct_stage_table(")
end = source.index("static bool direct_apply_prefix(", start)
section = source[start:end]
for old, new in [
    ("out.data + (size_t)prior.len * width", "out.data + (size_t)(prior.len - storage_start) * width"),
    ("out.data + (size_t)i * width", "out.data + (size_t)(i - storage_start) * width"),
    ("out.data + (size_t)id * width", "out.data + (size_t)(id - storage_start) * width"),
    ("    direct_discard_table(table);", "    if (patchwise) direct_drop_patches(table);\n    else direct_discard_table(table);"),
]:
    assert section.count(old) == 1, old
    section = section.replace(old, new)
source = source[:start] + section + source[end:]

replace("""        StateRows rows = direct_rows[table];
        if (!rows.data) continue;
        const int64_t id = record.id;
        if (rows.width != (int64_t)width || id >= rows.len) return false;
        uint8_t *into = rows.data + (size_t)id * width;""",
        """        StateRows rows = direct_rows[table];
        const int64_t id = record.id;
        uint8_t *into;
        if (direct_patches[table].suffix.data) {
            into = direct_patch_prefix(table, id, width);
            if (!into) return false;
        } else {
            if (!rows.data) continue;
            if (rows.width != (int64_t)width || id >= rows.len) return false;
            into = rows.data + (size_t)id * width;
        }""")
replace("""    if (direct_rows[T_C_scopes].data) {
        uint8_t *root = direct_rows[T_C_scopes].data;""",
        """    if (direct_rows[T_C_scopes].data || direct_patches[T_C_scopes].suffix.data) {
        uint8_t *root = direct_rows[T_C_scopes].data ? direct_rows[T_C_scopes].data :
                        direct_patch_prefix(T_C_scopes, 0, 94);
        SPARSE_REQUIRE(root);""")
replace("""    if (in->first != prior.len && in->first != 0) return false;
    StateRows dst = direct_copy_table(p, c, table, in->width, in->end);""",
        """    if (in->first != prior.len && in->first != 0) return false;
    if (direct_patchwise_table(table) && in->first == prior.len) {
        if (!direct_begin_patches(table, prior, in->end, in->width)) return false;
        memcpy(direct_patches[table].suffix.data, in->data,
               (size_t)(in->end - in->first) * in->width);
        return true;
    }
    StateRows dst = direct_copy_table(p, c, table, in->width, in->end);""")
# Reuse the two complete root indexes instead of recopying them.
replace("""    ok &= direct_stage_supplied(p, c, T_C_root_nodes, &projected_root_indexes[0]);
    ok &= direct_stage_supplied(p, c, T_C_root_symbols, &projected_root_indexes[1]);""",
        """    const int root_tables[] = {T_C_root_nodes, T_C_root_symbols};
    for (size_t i = 0; i < DELTA_COUNT(root_tables); ++i) {
        BuildRows *in = &projected_root_indexes[i];
        if (!direct_patchwise_active()) {
            ok &= direct_stage_supplied(p, c, root_tables[i], in);
        } else if (!in->data || in->first != 0 || in->width != 4 ||
                   in->end < owner_table(p, c, root_tables[i]).len) {
            ok = false;
        } else {
            direct_rows[root_tables[i]] = (StateRows){in->data, in->end, 4};
            *in = (BuildRows){0};
        }
    }""")
replace("        if (direct_rows[table].data || (direct_segments_active &&",
        "        if (direct_rows[table].data || direct_patches[table].suffix.data || (direct_segments_active &&")
replace("""        const StateRows rows = direct_rows[table];
        if (!rows.data) continue;
        GRef ref""",
        """        const StateRows rows = direct_rows[table];
        if (direct_patches[table].suffix.data) {
            written += direct_publish_patches(p, c, table);
            continue;
        }
        if (!rows.data) continue;
        GRef ref""")
replace("""        if (direct_inventory_active) direct_inventory_report(p, c);
        if (direct_rows_staged && !installed) compare_direct_rows(p, c);
        if (installed) for (int table = 0; table < DELTA_TABLES; ++table) direct_discard_table(table);""",
        """        if (direct_inventory_active) direct_check_patches(p, c, inventory_before);
        if (direct_inventory_active) direct_inventory_report(p, c);
        if (direct_rows_staged && !installed) compare_direct_rows(p, c);
        if (installed) for (int table = 0; table < DELTA_TABLES; ++table) direct_discard_table(table);
        for (int table = 0; table < DELTA_TABLES; ++table) direct_drop_patches(table);""")
args.output.write_text(source)
