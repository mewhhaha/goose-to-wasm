#!/usr/bin/env python3
"""Measure a member-requirements observer inside the first worker's image."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("helper", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


hook = "static void cycle_check(GRef p, GRef c, int64_t fn, int backedge);\n"
replace(hook, hook + '''typedef struct {
    uint64_t start;
    int64_t fn, frames, specs, diagnostics;
    GRef program, checker;
} FirstMemberStamp;
static FirstMemberStamp first_member_enter(GRef p, GRef c, int64_t fn);
static void first_member_exit(FirstMemberStamp *stamp);
''')
entry = ("G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,"
         "g_t1515 g_s9539,g_t5 g_s9540) {\n")
replace(entry, entry + '''FirstMemberStamp member_stamp __attribute__((cleanup(first_member_exit))) =
    first_member_enter(g_s9538, g_s9539, g_s9540);
''')
ahead = "static int64_t first_lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,\n"
replace(ahead, args.helper.read_text() + "\n" + ahead)

replace(
    """            if (first_prelude_only) {
                SPARSE_REQUIRE(close(first_native_signals[0]) == 0);
            } else {
                if (first_dual_snapshot) first_install_worker_replicas();
                if (first_dual_access_probe) first_worker_access_stage = 0;""",
    """            pid_t member_probe = 0;
            if (first_prelude_only) {
                SPARSE_REQUIRE(close(first_native_signals[0]) == 0);
            } else {
                if (first_dual_snapshot) first_install_worker_replicas();
                if (first_compile_predecessor)
                    member_probe = first_member_start(base, p, c, check);
                if (first_dual_access_probe) first_worker_access_stage = 0;""",
)
replace(
    """            if (first_dual_access_probe) first_report_worker_access();
            first_finish_worker_owners(p, c);
            _exit(0);""",
    """            if (first_dual_access_probe) first_report_worker_access();
            first_finish_worker_owners(p, c);
            first_member_reap(member_probe);
            _exit(0);""",
)
args.output.write_text(source)
