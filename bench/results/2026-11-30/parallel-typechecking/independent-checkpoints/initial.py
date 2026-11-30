#!/usr/bin/env python3
"""Fork a direct complete worker beside the initOpen checkpoint worker."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static int stream_stage;', '''static int stream_stage;
static bool independent_complete;''')
replace('static LookWork stream_work, *stream_result;', '''static LookWork stream_work, *stream_result;
static pid_t second_worker;
static int second_append_fd = -1;''')
replace('    if (!option) return;\n    char extra;', '''    if (!option) return;
    independent_complete = getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") != NULL;
    char extra;''')
replace('    SPARSE_REQUIRE(pipe(stream_owner_fd) == 0 && pipe(stream_packet_fd) == 0);', '''    SPARSE_REQUIRE(pipe(stream_owner_fd) == 0 && pipe(stream_packet_fd) == 0);
    if (independent_complete && append_fd >= 0) {
        second_append_fd = memfd_create("goose-complete-appends", MFD_CLOEXEC);
        SPARSE_REQUIRE(second_append_fd >= 0 &&
                       ftruncate(second_append_fd, (off_t)append_file_size()) == 0);
    }''')
replace('        if (carry_domain(domain)) {\n            stream_map[domain]', '''        if (!independent_complete && carry_domain(domain)) {
            stream_map[domain]''')
replace('        stream_packet->protection_start = native_shared->protection_start;\n        stream_packet->work_start = native_shared->work_start;', '''        if (!independent_complete) {
            stream_packet->protection_start = native_shared->protection_start;
            stream_packet->work_start = native_shared->work_start;
        }''')
replace('    look_state.demand = stream_demand;\n}', '''    look_state.demand = stream_demand;
    if (independent_complete) {
        if (append_fd >= 0) SPARSE_REQUIRE(close(append_fd) == 0);
        append_fd = second_append_fd;
        second_append_fd = -1;
        freeze_appends = false;
    }
}''')
replace('static void stream_reap(void) {', '''static void reap_second_worker(void) {
    if (second_worker > 0) {
        int status;
        pid_t got;
        do { got = waitpid(second_worker, &status, 0); } while (got < 0 && errno == EINTR);
        SPARSE_REQUIRE(got == second_worker);
        second_worker = 0;
    }
}

static void stream_reap(void) {
    reap_second_worker();''')
replace('    if (stream_target >= 0) {\n        work->began', '''    if (stream_target >= 0) {
        work->began''')
replace('    if (stream_target >= 0 && stream_stage == 0 && !freeze_appends) return false;', '''    if (stream_target >= 0 && stream_stage == 0 && !freeze_appends && !independent_complete)
        return false;''')
replace('static int64_t lookahead(int64_t base,', '''static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {
    if (!independent_complete) return;
    second_worker = fork();
    SPARSE_REQUIRE(second_worker >= 0);
    if (second_worker != 0) return;

    delta_child = 1;
    owner_enter('W');
    for (int end = 0; end < 2; ++end) {
        SPARSE_REQUIRE(close(owned_fd[end]) == 0 && close(native_signals[end]) == 0);
    }
    stream_next(WORKER);
    checkpoint_root = stream_target;
    checkpoint_program = p;
    checkpoint_checker = c;
    native_owner_stage(WORKER);
    native_track();
    native_shared->work_start = delta_ns();
    look_check(base, p, c, stream_target, check, &stream_work);
    fprintf(stderr, "LIVE_CHECKPOINT_MISSED %" PRId64 "\\n", checkpoint_stop);
    _exit(85);
}

static int64_t lookahead(int64_t base,''')
replace('        g_cpool_shutdown();\n        look_state.pid = fork();', '''        g_cpool_shutdown();
        start_complete_worker(base, p, c, check);
        look_state.pid = fork();''')
replace('            stream_detach(WORKER);\n            native_owner_stage(WORKER);', '''            if (independent_complete) {
                for (int end = 0; end < 2; ++end) {
                    SPARSE_REQUIRE(close(stream_owner_fd[end]) == 0 && close(stream_packet_fd[end]) == 0);
                }
                if (second_append_fd >= 0) SPARSE_REQUIRE(close(second_append_fd) == 0);
                stream_packet = NULL;
            } else {
                stream_detach(WORKER);
            }
            native_owner_stage(WORKER);''')
replace('            stream_accept_first(p, c);\n            stream_next(PREDECESSOR);', '''            stream_accept_first(p, c);
            if (independent_complete) {
                int status;
                pid_t got;
                do { got = waitpid(look_state.pid, &status, 0); } while (got < 0 && errno == EINTR);
                SPARSE_REQUIRE(got == look_state.pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
                look_state.pid = second_worker;
                second_worker = 0;
            }
            stream_next(PREDECESSOR);''')
args.output.write_text(s)
