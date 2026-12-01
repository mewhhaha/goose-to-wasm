#!/usr/bin/env python3
"""Use the ordered caller for a worker's entry frame and audit row identities."""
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


point = "    size_t summary_receipt_count;"
replace(point, """    int64_t worker_frame, worker_path, ordered_path, worker_needs, ordered_needs;
""" + point)
point = """    begin_build_journal(p, c, true);
    CheckpointSpan charge_start, charge_end;"""
replace(point, """    if (direct_build_mode && build_meta) {
        build_meta->worker_frame = frames;
        build_meta->worker_path = ((DeltaChecker *)g_address(c))->C_need_path;
    }
""" + point)
point = """    if (trim) trim_build_work((DeltaChecker *)g_address(c), floor, trim, 'W');
    finish_build_journal(p, c);"""
replace(point, """    if (trim) trim_build_work((DeltaChecker *)g_address(c), floor, trim, 'W');
    if (direct_build_mode && build_meta)
        build_meta->worker_needs = owner_table(p, c, T_C_needs).len;
    finish_build_journal(p, c);""")
point = """        if (build_compare_appends) owner_lengths(p, c, build_meta->ordered_start);
        finish_build_journal(p, c);"""
replace(point, """        if (build_compare_appends) owner_lengths(p, c, build_meta->ordered_start);
        if (direct_build_mode && build_meta) {
            build_meta->ordered_path = ((DeltaChecker *)g_address(c))->C_need_path;
            build_meta->ordered_needs = owner_table(p, c, T_C_needs).len;
        }
        finish_build_journal(p, c);""")
point = "static void stage_plain_projections(void) {"
replace(point, Path(__file__).with_name("frames.c").read_text() + "\n" + point)
point = """            unresolved_relocation = false;
            state_relocate(table, into);
            unresolved += unresolved_relocation;"""
replace(point, """            unresolved_relocation = false;
            const bool reparent = table == T_C_need_frames && can_reparent_entry_frame(w, into);
            state_relocate(table, into);
            if (reparent) {
                live_set_word(into, 8, build_meta->ordered_path);
                fprintf(stderr, "LIVE_ENTRY_FRAME %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
                        w, id, build_meta->worker_path, build_meta->ordered_path);
            }
            unresolved += unresolved_relocation;""")
point = """        free(proposed->data);
        *proposed = (BuildRows){0};"""
replace(point, """        if (direct_build_mode && getenv("GOOSE_NATIVE_RELOCATION_SETS"))
            audit_projected_row_keys(domain, proposed, actual);
""" + point)
args.output.write_text(source)
