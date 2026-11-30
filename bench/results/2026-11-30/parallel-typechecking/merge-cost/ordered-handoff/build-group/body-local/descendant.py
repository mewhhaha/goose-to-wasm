#!/usr/bin/env python3
"""Stage a body-only build packet while the complete result is being encoded."""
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
    "static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {",
    """// This experiment targets the stable call and declaration in the frozen Blot2 input.
enum { BUILD_ORDERED_CALL = 1038519, BUILD_ORDERED_BODY = 1034809 };
static pid_t build_complete_owner;

static int await_build_process(pid_t child) {
    int status;
    pid_t got;
    do { got = waitpid(child, &status, 0); } while (got < 0 && errno == EINTR);
    return got == child ? status : -1;
}

static void reap_build_complete_owner(void) {
    if (build_complete_owner > 0) {
        SPARSE_REQUIRE(await_build_process(build_complete_owner) == 0);
        build_complete_owner = 0;
    }
}

static pid_t stage_build_body(int64_t base, GRef p, GRef c, LeaseCheck check) {
    if (!getenv("GOOSE_NATIVE_BUILD_DESCENDANT")) return 0;
    SPARSE_REQUIRE(independent_complete && !prelude_only && !early_frontend &&
                   !dual_snapshot && append_fd < 0 && !worker_access_probe);
    if (!delta_capture(g_address(p), g_address(c))) {
        fputs("LIVE_BUILD_DELTA_UNSUPPORTED\\n", stderr);
        return 0;
    }
    const int original = open("/proc/self/mem", O_RDONLY | O_CLOEXEC);
    if (original < 0) return 0;
    g_cpool_shutdown();
    pid_t worker = fork();
    if (worker != 0) {
        close(original);
        return worker;
    }

    // The complete worker only reads its tables after this fork. All of its
    // appends are private. The descendant can take a new dirty baseline.
    close(owned_fd[1]);
    close(native_signals[1]);
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        const SparseBefore *meta = &sparse_before[table];
        if (meta->limit > meta->first)
            SPARSE_REQUIRE(mprotect((void *)meta->first, meta->limit - meta->first,
                                   PROT_READ | PROT_WRITE) == 0);
    }
    SPARSE_REQUIRE(sigaction(SIGSEGV, &sparse_previous, NULL) == 0);
    delta_child = 1;
    owned_side = -1;
    owner_stop();
    root_input = NULL;
    delta_page = native_page;
    delta_parent_mem = original;
    delta_reuse_prefix = true;
    delta_profile_tables = getenv("GOOSE_DELTA_PROFILE_TABLES") != NULL;
    delta_shared = mmap(NULL, DELTA_LIMIT, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(delta_shared != MAP_FAILED);
    delta_clear = open("/proc/self/clear_refs", O_WRONLY | O_CLOEXEC);
    delta_pagemap = open("/proc/self/pagemap", O_RDONLY | O_CLOEXEC);
    if (delta_clear < 0 || delta_pagemap < 0 || write(delta_clear, "4\\n", 2) != 2) _exit(6);
    const int64_t diagnostics = owner_table(p, c, T_P_diagnostics).len;
    const int64_t frames = owner_table(p, c, T_C_need_frames).len;
    const g_t17 target = look_node((DeltaProgram *)g_address(p), BUILD_ORDERED_BODY);
    SPARSE_REQUIRE(target.f2 == 3 && (target.f1 & 384) == 0 && target.f8 >= 0);
    LookWork work = {0};
    look_check(base, p, c, BUILD_ORDERED_BODY, check, &work);
    const int64_t added_diagnostics = owner_table(p, c, T_P_diagnostics).len - diagnostics;
    fprintf(stderr, "LIVE_BUILD_DESCENDANT %" PRIu64 " %" PRIu64 " %" PRId64
            " %" PRId64 "\\n", work.began, work.ended,
            owner_table(p, c, T_C_need_frames).len - frames, added_diagnostics);
    if (!added_diagnostics) {
        delta_pack(g_address(p), g_address(c));
        fprintf(stderr, "LIVE_BUILD_BODY_PACKET %" PRIu64 " %" PRIu64 " %" PRIu64
                " %" PRIu64 " %" PRIu64 "\\n", delta_ns(), delta_shared->size,
                delta_shared->ranges, delta_shared->live_bytes, delta_shared->appended_bytes);
    }
    _exit(0);
}

static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {""",
)
replace(
    """    look_check(base, p, c, stream_target, check, look_state.result);
    native_finish(p, c);
    native_owner_finish(p, c, WORKER);
    report_worker_access();
    _exit(0);""",
    """    look_check(base, p, c, stream_target, check, look_state.result);
    pid_t build_worker = stage_build_body(base, p, c, check);
    native_finish(p, c);
    native_owner_finish(p, c, WORKER);
    report_worker_access();
    if (build_worker > 0) {
        int status = await_build_process(build_worker);
        fprintf(stderr, "LIVE_BUILD_DESCENDANT_EXIT %d\\n", status);
    }
    _exit(0);""",
)
replace(
    """        int status;
        pid_t got;
        do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
        if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        look_state.pid = 0;
        if (prelude_only""",
    """        int status;
        pid_t got;
        if (getenv("GOOSE_NATIVE_BUILD_DESCENDANT") && independent_complete && stream_stage == 1) {
            build_complete_owner = look_state.pid;
            SPARSE_REQUIRE(atexit(reap_build_complete_owner) == 0);
        } else {
            do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
            if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        }
        look_state.pid = 0;
        if (prelude_only""",
)
replace(
    """    int64_t ahead = lookahead(base, p, c, node, target, check);
    if (ahead != 0) return ahead;""",
    """    int64_t ahead = lookahead(base, p, c, node, target, check);
    if (ahead != 0) return ahead;
    if (node == BUILD_ORDERED_CALL && target == BUILD_ORDERED_BODY &&
        getenv("GOOSE_NATIVE_BUILD_SPAN")) {
        const int64_t frames = owner_table(p, c, T_C_need_frames).len;
        const int64_t diagnostics = owner_table(p, c, T_P_diagnostics).len;
        LookWork work = {0};
        look_check(base, p, c, target, check, &work);
        fprintf(stderr, "LIVE_BUILD_ORDERED %" PRIu64 " %" PRIu64 " %" PRId64
                " %" PRId64 "\\n", work.began, work.ended,
                owner_table(p, c, T_C_need_frames).len - frames,
                owner_table(p, c, T_P_diagnostics).len - diagnostics);
        reap_build_complete_owner();
        return -1;
    }""",
)
args.output.write_text(source)
