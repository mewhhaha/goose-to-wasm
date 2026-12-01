#!/usr/bin/env python3
"""Stage list headers sparsely and rebuild the effect lookup from its rows."""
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


point = "static bool stage_build_list(GRef p, GRef c, bool effects, const BuildRows *append,"
replace(point, "static bool direct_patchwise_active(void);\n\n" + point)
replace("    uint8_t *old_lists = malloc((size_t)capacity * 20 + 1);",
        """    const bool patchwise = direct_patchwise_active();
    uint8_t *old_lists = patchwise ? NULL : malloc((size_t)capacity * 20 + 1);""")
replace("""    SPARSE_REQUIRE(links && patches && old_lists && old_rows);
    if (lists.len) memcpy(old_lists, lists.data, (size_t)lists.len * 20);""",
        """    SPARSE_REQUIRE(links && patches && (patchwise || old_lists) && old_rows);
    if (old_lists && lists.len) memcpy(old_lists, lists.data, (size_t)lists.len * 20);""")

point = "static bool direct_stage_lists(GRef p, GRef c, BuildListProjection *list) {"
code = Path(__file__).with_name("lists.c").read_text()
lists, effect = code.split("/* Effect keys */", 1)
replace(point, lists + "\n" + point)
replace("""    if (!list->patches || !direct_rows[list->table].data) return false;
    StateRows heads;""",
        """    if (!list->patches || !direct_rows[list->table].data) return false;
    if (direct_patchwise_active()) return direct_stage_list_patches(p, c, list);
    StateRows heads;""")
point = "static void *direct_effect_job(void *unused) {"
replace(point, effect + "\n" + point)
replace("""    state_effect_index(&direct_checker);
    return NULL;""",
        """    if (direct_patches[T_C_effect_lists].suffix.data) direct_patch_effect_index(&direct_checker);
    else state_effect_index(&direct_checker);
    return NULL;""")
args.output.write_text(source)
