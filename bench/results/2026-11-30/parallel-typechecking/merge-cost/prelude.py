#!/usr/bin/env python3
"""Stop the first worker when the second worker's root inputs are complete."""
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


replace('static bool independent_complete;', 'static bool independent_complete, prelude_only;')
replace('    independent_complete = getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") != NULL;', '''    independent_complete = getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") != NULL;
    prelude_only = getenv("GOOSE_NATIVE_CHECKPOINT_PRELUDE_ONLY") != NULL;
    SPARSE_REQUIRE(!prelude_only || independent_complete);''')
replace('''    SPARSE_REQUIRE(sscanf(option, "%" SCNd64 ":%" SCNd64 "%c", &stream_demand,''', '''    SPARSE_REQUIRE(!prelude_only || (root_input && root_scope_count));
    SPARSE_REQUIRE(sscanf(option, "%" SCNd64 ":%" SCNd64 "%c", &stream_demand,''')
replace('''        send_root_input();
        root_transferred = true;''', '''        send_root_input();
        if (prelude_only) {
            for (size_t i = 0; i < root_scope_count; ++i)
                SPARSE_REQUIRE(__atomic_load_n(&root_scopes[i].verified, __ATOMIC_RELAXED));
            fprintf(stderr, "LIVE_PRELUDE_COMPLETE %" PRIu64 "\\n", delta_ns());
            _exit(0);
        }
        root_transferred = true;''')
replace('''static void stream_forget_map(void) {''', '''static void prelude_enter_ordered(void) {
    SPARSE_REQUIRE(stream_packet && second_worker > 0 && look_state.pid > 0);
    for (int end = 0; end < 2; ++end) {
        SPARSE_REQUIRE(close(owned_fd[end]) == 0 && close(native_signals[end]) == 0);
    }
    SPARSE_REQUIRE(munmap(native_shared, sizeof *native_shared) == 0);
    SPARSE_REQUIRE(munmap(owned, sizeof *owned) == 0);
    SPARSE_REQUIRE(munmap(look_state.result, sizeof *look_state.result) == 0);
    pid_t prelude = look_state.pid;
    look_state.pid = second_worker;
    second_worker = prelude;
    stream_next(PREDECESSOR);
}

static void stream_forget_map(void) {''')
replace('''            native_owner_stage(WORKER);
            native_track();
            if (native_shared) native_shared->work_start = delta_ns();''', '''            native_owner_stage(WORKER);
            if (prelude_only) {
                SPARSE_REQUIRE(close(native_signals[0]) == 0);
            } else {
                native_track();
            }
            if (native_shared) native_shared->work_start = delta_ns();''')
replace('''        owner_enter('P');
        stream_detach(PREDECESSOR);
        if (stream_target >= 0) SPARSE_REQUIRE(atexit(stream_reap) == 0);''', '''        owner_enter('P');
        if (prelude_only) prelude_enter_ordered();
        else stream_detach(PREDECESSOR);
        if (stream_target >= 0) SPARSE_REQUIRE(atexit(stream_reap) == 0);''')
replace('''        if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        look_state.pid = 0;
        stream_forget_map();''', '''        if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        look_state.pid = 0;
        if (prelude_only) {
            do { got = waitpid(second_worker, &status, 0); } while (got < 0 && errno == EINTR);
            SPARSE_REQUIRE(got == second_worker && WIFEXITED(status) && WEXITSTATUS(status) == 0);
            second_worker = 0;
        }
        stream_forget_map();''')
args.output.write_text(s)
