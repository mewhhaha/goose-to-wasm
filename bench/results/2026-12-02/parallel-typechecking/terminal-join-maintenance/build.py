#!/usr/bin/env python3
"""Overlap terminal prepare page maintenance with the existing packet cleanup."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def substitute(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


start = "static void restore_prepare_pages(GRef p, GRef c) {"
substitute(start, """static HugeExtent prepare_restore_extent(GRef p, GRef c, int table, bool full) {
    HugeExtent current = huge_extent(p, c, table);
    if (full) return current;
    const SparseBefore *launch = &sparse_before[table];
    GArray array = sparse_array((DeltaProgram *)g_address(p), (DeltaChecker *)g_address(c), table);
    uintptr_t seam = ((uintptr_t)array.data + (size_t)launch->array.len * launch->width)
                     & ~(uintptr_t)(huge_bytes - 1);
    if (seam < current.first || seam >= current.end) return (HugeExtent){0};
    return (HugeExtent){seam, seam + huge_bytes};
}

""" + Path(__file__).with_name("seam.c").read_text() + "\n" + start)
substitute("""        HugeExtent current = huge_extent(p, c, table);
        if (!full) {
            const SparseBefore *launch = &sparse_before[table];
            GArray array = sparse_array((DeltaProgram *)g_address(p), (DeltaChecker *)g_address(c), table);
            uintptr_t seam = ((uintptr_t)array.data + (size_t)launch->array.len * launch->width)
                             & ~(uintptr_t)(huge_bytes - 1);
            if (seam < current.first || seam >= current.end) continue;
            current = (HugeExtent){seam, seam + huge_bytes};
        }
""", "        HugeExtent current = prepare_restore_extent(p, c, table, full);\n")
substitute("        bool shadow = install_mode == 1 && ordered_prelude_mode && getenv(\"GOOSE_NATIVE_SHADOW_GROUP\");",
           "        PrepareSeamWork seam_work = {0};\n"
           "        bool shadow = install_mode == 1 && ordered_prelude_mode && getenv(\"GOOSE_NATIVE_SHADOW_GROUP\");")
substitute("            if (profile_state_parts) segment = delta_ns();\n            if (!retire_consumed_packet()) native_close();",
           "            if (three_checkpoints && target == 1028544 && install_mode == 2 &&\n"
           "                !getenv(\"GOOSE_NATIVE_DATA_PAGES\")) begin_prepare_seams(&seam_work, p, c);\n"
           "            if (profile_state_parts) segment = delta_ns();\n            if (!retire_consumed_packet()) native_close();")
substitute("""        if (install_mode == 2 && ((three_checkpoints && target == 1028544) ||
                                 (payload_root && independent_complete && stream_stage == 1)))
            restore_prepare_pages(p, c);""", """        if (!seam_work.count && install_mode == 2 && ((three_checkpoints && target == 1028544) ||
                                 (payload_root && independent_complete && stream_stage == 1)))
            restore_prepare_pages(p, c);""")
substitute("""        native_owner_close();
        if (checkpoint_span_enabled) {
            checkpoint_span_report();""", """        native_owner_close();
        if (seam_work.count) finish_prepare_seams(&seam_work, p, c);
        if (checkpoint_span_enabled) {
            checkpoint_span_report();""")
args.output.write_text(source)
