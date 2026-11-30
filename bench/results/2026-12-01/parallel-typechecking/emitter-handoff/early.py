#!/usr/bin/env python3
"""Stage build from an earlier ordinary call inside the complete worker."""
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


replace(
    """        fprintf(stderr, "LIVE_BUILD_FRAME %c %" PRId64 " %" PRId64 " %" PRId64
                " %" PRId32 " %" PRId64 " %" PRId32 " %.*s\\n", role, i, parent,
                function, kind, position, cell32(token, 24), (int)length,
                (const char *)text.data + path);""",
    """        char line[PIPE_BUF];
        int written = snprintf(line, sizeof line, "LIVE_BUILD_FRAME %c %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId32 " %" PRId64 " %" PRId32
                " %.*s\\n", role, i, parent, function, kind, position,
                cell32(token, 24), (int)length, (const char *)text.data + path);
        if (written > 0 && (size_t)written < sizeof line)
            (void)write(STDERR_FILENO, line, (size_t)written);""",
)
replace(
    """static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {""",
    """static pid_t build_branch;
static bool build_in_complete, trace_build_calls;
static int64_t build_launch_call = -1;
static uint64_t build_complete_start;

static bool can_branch_build(void) {
    if (!root_transferred || gs_contain || g_transfer_pending || g_cpool_scratch_count || !owned)
        return false;
    const OwnedTape *active = &owned->side[WORKER];
    for (int32_t i = 0; i < active->depth; ++i) {
        const OwnedEvent *event = &active->events[active->stack[i]];
        if (event->category != 1) continue;
        for (size_t j = 0; j < root_scope_count; ++j)
            if (event->function == root_scopes[j].function) return false;
    }
    return true;
}

static void stage_build_at_call(int64_t base, GRef p, GRef c, int64_t call, int64_t target,
                                LeaseCheck check) {
    if (!build_in_complete || owned_side != WORKER || build_branch > 0) return;
    if (!trace_build_calls && call != build_launch_call) return;
    bool available = can_branch_build();
    uint64_t elapsed = delta_ns() - build_complete_start;
    if (trace_build_calls) {
        char line[256];
        int length = snprintf(line, sizeof line, "LIVE_BUILD_LAUNCH_CALL %" PRId64
                " %" PRId64 " %" PRIu64 " %d %" PRId64 "\\n", call, target, elapsed,
                available, owner_table(p, c, T_C_need_frames).len);
        if (length > 0 && (size_t)length < sizeof line)
            (void)write(STDERR_FILENO, line, (size_t)length);
    }
    if (!available || call != build_launch_call) return;

    // The intermediary retains an unchanged starting image for the descendant
    // while the actual complete worker continues with ordinary checking.
    g_cpool_shutdown();
    pid_t keeper = fork();
    if (keeper < 0) return;
    if (keeper > 0) {
        build_branch = keeper;
        fprintf(stderr, "LIVE_BUILD_EARLY_LAUNCH %" PRId64 " %" PRId64 " %" PRIu64 "\\n",
                call, target, elapsed);
        return;
    }
    build_in_complete = false;
    pid_t worker = stage_build_body(base, p, c, check);
    close(owned_fd[1]);
    close(native_signals[1]);
    if (worker <= 0) _exit(1);
    int status = await_build_process(worker);
    _exit(status == 0 ? 0 : 1);
}

static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {""",
)
replace(
    """    look_check(base, p, c, stream_target, check, look_state.result);
    pid_t build_worker = stage_build_body(base, p, c, check);""",
    """    const char *launch = getenv("GOOSE_NATIVE_BUILD_LAUNCH");
    trace_build_calls = getenv("GOOSE_NATIVE_TRACE_BUILD_CALLS") != NULL;
    if (launch) {
        char *end;
        int64_t site = strtoll(launch, &end, 10);
        SPARSE_REQUIRE(end != launch && !*end && site >= 0);
        build_launch_call = site;
    }
    build_in_complete = getenv("GOOSE_NATIVE_BUILD_DESCENDANT") != NULL;
    build_complete_start = delta_ns();
    look_check(base, p, c, stream_target, check, look_state.result);
    build_in_complete = false;
    uint64_t complete_elapsed = delta_ns() - build_complete_start;
    if (trace_build_calls)
        fprintf(stderr, "LIVE_COMPLETE_CHECK_NS %" PRIu64 "\\n", complete_elapsed);
    pid_t build_worker = build_branch > 0 ? build_branch : stage_build_body(base, p, c, check);""",
)
replace(
    """                                  LeaseCheck check) {
    if (lease_active || delta_child) return 0;""",
    """                                  LeaseCheck check) {
    if (build_in_complete && delta_child)
        stage_build_at_call(base, p, c, node, target, check);
    if (lease_active || delta_child) return 0;""",
)
args.output.write_text(source)
