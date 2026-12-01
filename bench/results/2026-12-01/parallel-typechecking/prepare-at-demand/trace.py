#!/usr/bin/env python3
"""Measure prepare subtrees without waiting for the terminal worker packet."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


anchor = "static bool probe_root_specialization(int64_t base, GRef p, GRef c,"
replace(anchor, r'''static int64_t trace_prepare_at_demand(int64_t base, GRef p, GRef c,
                                      int64_t target, LeaseCheck check,
                                      bool trace) {
    SPARSE_REQUIRE(install_mode == 2 && !prepare_ordered_tape);
    OwnedTape *prior = &owned->side[PREDECESSOR];
    SPARSE_REQUIRE(!closed_owner_depth);
    closed_owner_depth = prior->depth;
    for (int32_t i = 0; i < prior->depth; ++i) {
        const OwnedEvent *event = &prior->events[prior->stack[i]];
        closed_owner_tag[i] = event->category + 1;
        closed_owner_function[i] = event->function;
    }
    if (!trace) {
        if (kill(look_state.pid, SIGTERM) < 0) SPARSE_REQUIRE(errno == ESRCH);
        close(owned_fd[0]);
        reject_checker_worker(false);
        check(base, p, c, target);
        fputs("LIVE_PREP_CHECKED_IN_ORDER\n", stderr);
        return -1;
    }
    SPARSE_REQUIRE(profile_worker_overlap);
    prepare_ordered_tape = calloc(1, sizeof *prepare_ordered_tape);
    SPARSE_REQUIRE(prepare_ordered_tape);
    uint64_t start = delta_ns();
    look_check(base, p, c, target, check, &look_state.serial);
    uint64_t finish = delta_ns();
    OwnedTape *ordered = prepare_ordered_tape;
    prepare_ordered_tape = NULL;
    SPARSE_REQUIRE(!ordered->depth);
    capture_overlap_tokens(ordered, p, c);
    fprintf(stderr, "LIVE_PREP_AT_DEMAND %" PRIu64 " %" PRIu64 " %" PRId64 "\n",
            start, finish, owned->base[O_NODES]);
    report_overlap_tape(ordered, "prepare-live-ordered", owned->base[O_NODES], p, c);
    prepare_trace_events(ordered, 'S');
    free(ordered);

    // Keep the worker alive through the ordered check and inspect its completed
    // publication. The existing teardown still owns process and mapping release.
    siginfo_t status;
    int result;
    do { result = waitid(P_PID, (id_t)look_state.pid, &status, WEXITED | WNOWAIT); }
    while (result < 0 && errno == EINTR);
    SPARSE_REQUIRE(result == 0);
    if (status.si_code == CLD_EXITED && status.si_status == 0) {
        OwnedTape *worker = &owned->side[WORKER];
        report_overlap_tape(worker, "prepare-live-worker", owned->base[O_NODES], p, c);
        prepare_trace_events(worker, 'B');
        report_packet();
    }
    close(owned_fd[0]);
    reject_checker_worker(false);
    return -1;
}

''' + anchor)
anchor = """        if (!native_owner_demand(p, c))
            return reject_checker_worker(false);"""
replace(anchor, """        if (native_shared && three_checkpoints && target == 1028544 &&
            getenv("GOOSE_PREPARE_AT_DEMAND"))
            return trace_prepare_at_demand(base, p, c, target, check, profile_worker_overlap);

""" + anchor)
output.write_text(text)
