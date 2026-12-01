#!/usr/bin/env python3
"""Replay expression-root additions and shared-head writes in ordered state."""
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


point = "G_L52267 g_t0 g_fn52267(int64_t g_base,g_t1515 g_s8114,g_t5 g_s8115,g_t5 g_s8116,g_t5 g_s8117) {"
replace(point, """static void record_root_action(GRef, int64_t, int64_t, int);
""" + point)
point = "g_fn52196(g_base+0,g_v41,g_v42,g_v43);"
replace(point, point + "\nrecord_root_action(g_v41, g_v42, g_v43, 1);")
point = "g_fn52196(g_base+0,g_v15,g_v16,g_v17);"
replace(point, point + "\nrecord_root_action(g_v15, g_v16, g_s8120, 0);")
point = "enum { ROOT_INDEX_LIMIT = 32768 };"
replace(point, point + """
enum { ROOT_ACTION_LIMIT = 65536 };
typedef struct { int64_t value, arg, frame; int append; } RootAction;""")
point = "    RootIndexChange root_index_patch[ROOT_INDEX_LIMIT];"
replace(point, point + """
    bool root_action_record, root_action_overflow;
    size_t root_action_count;
    RootAction root_actions[ROOT_ACTION_LIMIT];""")
point = "static BuildPacketMeta *build_meta;"
replace(point, point + """

static void record_root_action(GRef c, int64_t value, int64_t arg, int append) {
    if (!delta_child || !build_record_tape || !build_meta || !build_meta->root_action_record) return;
    if (build_meta->root_action_count == ROOT_ACTION_LIMIT) {
        build_meta->root_action_overflow = true;
        return;
    }
    const int64_t frame = ((DeltaChecker *)g_address(c))->C_need_path;
    build_meta->root_actions[build_meta->root_action_count++] = (RootAction){value, arg, frame, append};
}""")
point = '        build_meta->root_index_audit = getenv("GOOSE_NATIVE_ROOT_INDEX_AUDIT") != NULL;'
replace(point, point + '\n        build_meta->root_action_record = getenv("GOOSE_NATIVE_ROOT_ACTION_JOURNAL") != NULL;')
point = "static void audit_plain_projections(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("root-actions.c").read_text() + "\n" + point)
point = "    stage_build_root_indexes(p, c);"
replace(point, """    if (!stage_root_actions(p, c)) stage_build_root_indexes(p, c);""")
args.output.write_text(source)
