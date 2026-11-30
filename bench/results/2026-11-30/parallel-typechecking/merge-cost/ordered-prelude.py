#!/usr/bin/env python3
"""Compute the shared prerequisites in the single completing worker."""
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


replace('static bool independent_complete, prelude_only;', '''static bool independent_complete, prelude_only;
static int64_t ordered_prelude[8];
static size_t ordered_prelude_count;''')
replace('''    prelude_only = getenv("GOOSE_NATIVE_CHECKPOINT_PRELUDE_ONLY") != NULL;
    SPARSE_REQUIRE(!prelude_only || independent_complete);''', '''    prelude_only = getenv("GOOSE_NATIVE_CHECKPOINT_PRELUDE_ONLY") != NULL;
    SPARSE_REQUIRE(!prelude_only || independent_complete);
    const char *checks = getenv("GOOSE_NATIVE_CHECKPOINT_ORDERED_PRELUDE");
    if (checks) {
        SPARSE_REQUIRE(prelude_only);
        while (*checks) {
            char *end;
            int64_t fn = strtoll(checks, &end, 10);
            SPARSE_REQUIRE(end > checks && fn >= 0 && (*end == 0 || *end == ','));
            SPARSE_REQUIRE(ordered_prelude_count < sizeof ordered_prelude / sizeof *ordered_prelude);
            g_t17 body = look_node((DeltaProgram *)g_address(p), fn);
            SPARSE_REQUIRE(body.f2 == 3 && (body.f1 & 384) == 0 && body.f8 >= 0);
            ordered_prelude[ordered_prelude_count++] = fn;
            checks = *end ? end + 1 : end;
        }
    }''')
replace('    SPARSE_REQUIRE(!prelude_only || (root_input && root_scope_count));', '''    SPARSE_REQUIRE(!prelude_only || ((root_input && root_scope_count) != (ordered_prelude_count != 0)));''')
replace('''    SPARSE_REQUIRE(stream_packet && second_worker > 0 && look_state.pid > 0);''', '''    SPARSE_REQUIRE(stream_packet && second_worker > 0 &&
                   (look_state.pid > 0 || ordered_prelude_count));''')
replace('''    bool compare_root_lists = stream_stage == 1 && root_scope_count &&
                              getenv("GOOSE_NATIVE_CHECKPOINT_ROOT_AUDIT");''', '''    bool compare_root_lists = stream_stage == 1 &&
                              (root_scope_count || ordered_prelude_count) &&
                              getenv("GOOSE_NATIVE_CHECKPOINT_ROOT_AUDIT");''')
replace('''    native_shared->work_start = delta_ns();
    look_check(base, p, c, stream_target, check, look_state.result);''', '''    native_shared->work_start = delta_ns();
    for (size_t i = 0; i < ordered_prelude_count; ++i) {
        int64_t fn = ordered_prelude[i];
        uint64_t start = delta_ns();
        check(base, p, c, fn);
        SPARSE_REQUIRE(look_node((DeltaProgram *)g_address(p), fn).f1 & 256);
        fprintf(stderr, "LIVE_ORDERED_PRELUDE %" PRId64 " %" PRIu64 "\\n", fn, delta_ns() - start);
    }
    look_check(base, p, c, stream_target, check, look_state.result);''')
replace('''        look_state.pid = fork();
        if (look_state.pid < 0) abort();
        if (look_state.pid == 0) {''', '''        if (!ordered_prelude_count) {
            look_state.pid = fork();
            if (look_state.pid < 0) abort();
        }
        if (!ordered_prelude_count && look_state.pid == 0) {''')
replace('''        if (prelude_only) {
            do { got = waitpid(second_worker, &status, 0); }''', '''        if (prelude_only && second_worker > 0) {
            do { got = waitpid(second_worker, &status, 0); }''')
args.output.write_text(s)
