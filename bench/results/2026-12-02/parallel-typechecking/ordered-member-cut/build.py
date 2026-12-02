#!/usr/bin/env python3
"""Move the member observer to selected actual checker call returns."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace("int64_t fn, frames, specs, diagnostics;",
        "int64_t fn, frames, specs, diagnostics, base;")
replace("first_member_enter(g_s9538, g_s9539, g_s9540);",
        "first_member_enter(g_s9538, g_s9539, g_s9540);\nmember_stamp.base = g_base;")
replace("static int first_member_mode;", """static int first_member_mode;
static int64_t first_member_cut = -1;
static pid_t first_member_pid;
static void first_member_after(FirstMemberStamp *stamp);
static void first_member_reap(pid_t pid);
""")
replace('        first_member_keys = combined_first_getenv("GOOSE_MEMBER_KEYS") != NULL;',
        '''        const char *cut = combined_first_getenv("GOOSE_MEMBER_RETURN");
        if (cut && !strcmp(cut, "headers")) first_member_cut = 229338;
        if (cut && !strcmp(cut, "infer")) first_member_cut = 294074;
        if (first_member_cut >= 0) first_member_mode = first_member_cut == 229338 ? 4 : 5;
        first_member_keys = combined_first_getenv("GOOSE_MEMBER_KEYS") != NULL;
''')
replace("    if (!first_member_keys || !specs) return;",
        """    if (!first_member_child && stamp->fn == first_member_cut) first_member_after(stamp);
    if (!first_member_keys) return;
    first_OwnerRows checked_nodes = first_owner_table(p, c, T_P_nodes);
    first_OwnerRows checked_frames = first_owner_table(p, c, T_C_need_frames);
    for (int64_t slot = stamp->frames; slot < checked_frames.len; ++slot) {
        const uint8_t *frame = first_owner_row(checked_frames, slot, 16);
        const int64_t fn = first_cell64(frame, 0), parent = first_cell64(frame, 8);
        const uint8_t *decl = first_owner_row(checked_nodes, fn, 64);
        fprintf(stderr, "LIVE_MEMBER_FRAME %c %" PRId64 " %" PRIu64 " %" PRId64
                " %" PRId64 " %d %" PRId64 "\\n",
                first_member_child ? 'W' : 'P', stamp->fn, stamp->start,
                slot - stamp->frames, fn, first_cell32(decl, 20),
                parent < stamp->frames ? -1 : parent - stamp->frames);
    }
    if (!specs) return;""")
replace("static GS_NORETURN void gs_end(int code) {\n    if (!gs_end_first()) gs_park();",
        "static void first_member_finish(void);\n"
        "static GS_NORETURN void gs_end(int code) {\n"
        "    if (!gs_end_first()) gs_park();\n    first_member_finish();")
replace(
    """static pid_t first_member_start(int64_t base, GRef p, GRef c, LeaseCheck check) {
    int mode = first_member_option();
    if (!mode) return 0;
    if (first_dual_snapshot && !first_replica_early_guard) {""",
    """static pid_t first_member_fork(int64_t base, GRef p, GRef c, LeaseCheck check, bool at_return) {
    int mode = first_member_option();
    if (!mode) return 0;
    if (at_return && first_dual_snapshot) {
        fputs("LIVE_MEMBER_UNAVAILABLE sparse-return-cut\\n", stderr);
        return 0;
    }
    if (first_dual_snapshot && !first_replica_early_guard) {""",
)
replace("    first_member_child = true;",
        """    first_member_child = true;
    if (at_return) {
        /* Suppress secondary launch and publication hooks in the isolated
         * observer. Its inherited program and checker remain private. */
        first_delta_child = true;
        first_prepare_ordered_tape = NULL;
        first_prepare_root_watching = false;
        first_expansion_trial_tape = NULL;
        track_expansion_clones = false;
        prepare_root_watching = false;
    }""")
replace(
    """    if (mode == 4) {
        check(base, p, c, 294074);
        check(base, p, c, 244625);""",
    """    if (mode == 4 || mode == 5) {
        if (mode == 4) check(base, p, c, 294074);
        check(base, p, c, 244625);""",
)
replace(
    """static void first_member_reap(pid_t pid) {
""",
    """static pid_t first_member_start(int64_t base, GRef p, GRef c, LeaseCheck check) {
    (void)first_member_option();
    if (first_member_cut >= 0) return 0;
    return first_member_fork(base, p, c, check, false);
}

static void first_member_finish(void) {
    first_member_reap(first_member_pid);
    first_member_pid = 0;
}

static void first_member_after(FirstMemberStamp *stamp) {
    if (first_member_pid) return;
    first_member_pid = first_member_fork(stamp->base, stamp->program, stamp->checker,
                                         g_fn145270, true);
}

static void first_member_reap(pid_t pid) {
""",
)
args.output.write_text(source)
