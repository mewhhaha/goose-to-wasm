#!/usr/bin/env python3
"""Separate the future complete check from the in-progress ancestor frames."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


anchor = 'static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {'
replace(anchor, r'''static void isolate_complete_stack(GRef p, GRef c) {
    if (!getenv("GOOSE_EARLY_ISOLATE_STACK")) return;
    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    OwnerRows stack = owner_table(p, c, T_C_checking);
    int64_t depth = checker->C_checking_count;
    SPARSE_REQUIRE(depth <= stack.len);
    // Keep the mainEntry -> run -> processSingle state shared by both calls.
    int64_t done = depth;
    while (done > 0 && cell64(owner_row(stack, done - 1, stack.width), 0) != 9208)
        --done;
    SPARSE_REQUIRE(done > 0);
    if (depth == done) return;
    checker->C_checking_count = done;
    fprintf(stderr, "LIVE_ISOLATED_CHECK_STACK %" PRId64 " %" PRId64 "\n", depth, done);
}

''' + anchor)
replace('''    if (dual_access_probe) worker_access_stage = 1;
    native_track();
    if (sparse) protect_worker_holes();
    native_shared->work_start = delta_ns();''', '''    if (dual_access_probe) worker_access_stage = 1;
    native_track();
    if (sparse) protect_worker_holes();
    isolate_complete_stack(p, c);
    native_shared->work_start = delta_ns();''')
output.write_text(value)
