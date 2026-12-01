#!/usr/bin/env python3
"""Publish a guarded direct-worker result and continue after the call."""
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


replace("    bool prefix_record, prefix_overflow;",
        """    bool prefix_record, prefix_overflow, install_ready;
    int64_t launch_expansion;
    DeltaProgram launch_program;
    DeltaChecker launch_checker;
    uint64_t active_scratch[4];""")
replace("static bool stage_direct_edges(GRef p, GRef c, BuildRows *out) {",
        "static bool direct_edges_ready, direct_roots_ready;\n\n"
        "static bool stage_direct_edges(GRef p, GRef c, BuildRows *out) {")
replace("if (domain == O_EDGES && stage_direct_edges(p, c, &plain_staged[i])) continue;",
        "if (domain == O_EDGES && (direct_edges_ready = stage_direct_edges(p, c, &plain_staged[i]))) continue;")
replace("if (!stage_root_actions(p, c)) stage_build_root_indexes(p, c);",
        "direct_roots_ready = stage_root_actions(p, c);\n    if (!direct_roots_ready) stage_build_root_indexes(p, c);")

replace("    OwnedTape *tape = expansion_trial_tape;",
        "    OwnedTape *tape = build_record_tape ? build_record_tape : expansion_trial_tape;")
point = "static pid_t stage_build_body(int64_t base, GRef p, GRef c, LeaseCheck check) {"
replace(point, """static void direct_worker_before(GRef p, GRef c);
static void direct_worker_after(GRef p, GRef c);
""" + point)
replace("    begin_build_journal(p, c, true);",
        """    begin_build_journal(p, c, true);
    if (getenv("GOOSE_NATIVE_DIRECT_PREFIX") && direct_build_mode) direct_worker_before(p, c);""")
replace("    if (trim) trim_build_work((DeltaChecker *)g_address(c), floor, trim, 'W');",
        """    if (trim) trim_build_work((DeltaChecker *)g_address(c), floor, trim, 'W');
    if (getenv("GOOSE_NATIVE_DIRECT_PREFIX") && direct_build_mode) direct_worker_after(p, c);""")
replace("    prepare_direct_build_journal(p, c);",
        """    prepare_direct_build_journal(p, c);
    if (getenv("GOOSE_NATIVE_DIRECT_PREFIX")) track_expansion_clones = 1;""")

replace("static bool direct_rows_staged;",
        "static bool direct_rows_staged, direct_rows_complete;")
replace("    for (size_t i = 0; i < DELTA_COUNT(build_projection); ++i) {\n        if (!direct_stage_table",
        "    bool complete = staged_patches != NULL;\n"
        "    for (size_t i = 0; i < DELTA_COUNT(build_projection); ++i) {\n        if (!direct_stage_table")
replace("            fprintf(stderr, \"LIVE_DIRECT_TABLE_REJECT %d\\n\", build_projection[i].table);",
        """            {
                complete = false;
                fprintf(stderr, "LIVE_DIRECT_TABLE_REJECT %d\\n", build_projection[i].table);
            }""")
replace("""    for (size_t i = 0; i < DELTA_COUNT(extra); ++i)
        if (!direct_stage_table(p, c, extra[i][0], extra[i][1], NULL))
            fprintf(stderr, "LIVE_DIRECT_TABLE_REJECT %d\\n", extra[i][0]);""",
        """    for (size_t i = 0; i < DELTA_COUNT(extra); ++i) {
        if (direct_stage_table(p, c, extra[i][0], extra[i][1], NULL)) continue;
        complete = false;
        fprintf(stderr, "LIVE_DIRECT_TABLE_REJECT %d\\n", extra[i][0]);
    }""")
replace("    direct_rows_staged = true;", "    direct_rows_staged = true;\n    direct_rows_complete = complete && prefix;")

point = "static int64_t lease_begin_native(int64_t base, GRef p, GRef c, int64_t node, int64_t target,\n"
replace(point, Path(__file__).with_name("install.c").read_text() + "\n" + point)
replace("        look_check(base, p, c, target, check, &work);\n        if (charge)",
        """        const bool installed = getenv("GOOSE_NATIVE_DIRECT_INSTALL") &&
                               install_direct_rows(p, c, target);
        if (!installed) look_check(base, p, c, target, check, &work);
        else work.began = work.ended = delta_ns();
        if (charge)""")
replace("        if (direct_inventory_active) direct_inventory_report(p, c);\n"
        "        if (direct_rows_staged) compare_direct_rows(p, c);",
        """        if (direct_inventory_active) direct_inventory_report(p, c);
        if (direct_rows_staged && !installed) compare_direct_rows(p, c);
        if (installed) for (int table = 0; table < DELTA_TABLES; ++table) direct_discard_table(table);""")
replace("if (audit && !inspect_build_packet(p, c, ordered_demand))",
        "if (audit && !installed && !inspect_build_packet(p, c, ordered_demand))")
args.output.write_text(source)
