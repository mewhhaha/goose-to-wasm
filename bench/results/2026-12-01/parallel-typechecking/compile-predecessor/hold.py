#!/usr/bin/env python3
"""Measure the standalone launch with the same snapshot held by an idle worker."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('static bool three_checkpoints, compile_predecessor;',
        'static bool three_checkpoints, compile_predecessor;\nstatic int compile_hold[2] = {-1, -1};')
replace('''        if (!ordered_prelude_mode) {
            look_state.pid = fork();''',
        '''        if (compile_predecessor && getenv("GOOSE_COMPILE_HOLD_SNAPSHOT"))
            SPARSE_REQUIRE(pipe(compile_hold) == 0);
        if (!ordered_prelude_mode) {
            look_state.pid = fork();''')
replace('''        if (!ordered_prelude_mode && look_state.pid == 0) {
            if (continued_check) {''',
        '''        if (!ordered_prelude_mode && look_state.pid == 0) {
            if (compile_hold[0] >= 0) {
                SPARSE_REQUIRE(close(compile_hold[1]) == 0);
                char unused;
                ssize_t received;
                do { received = read(compile_hold[0], &unused, 1); } while (received < 0 && errno == EINTR);
                _exit(received == 0 ? 0 : 83);
            }
            if (continued_check) {''')
replace('''        if (dual_snapshot) drop_worker_replicas();
        if (continued_check) {''',
        '''        if (compile_hold[0] >= 0) {
            SPARSE_REQUIRE(close(compile_hold[0]) == 0);
            compile_hold[0] = -1;
        }
        if (dual_snapshot) drop_worker_replicas();
        if (continued_check) {''')
replace('''        if (checkpoint_span_enabled) checkpoint_span_read(&checkpoint_demand);
        if (target != look_state.callee) abort();
        if (peer_at_demand) peer_producer_complete();''',
        '''        if (checkpoint_span_enabled) checkpoint_span_read(&checkpoint_demand);
        if (target != look_state.callee) abort();
        if (compile_hold[1] >= 0) {
            SPARSE_REQUIRE(close(compile_hold[1]) == 0 && close(owned_fd[0]) == 0);
            compile_hold[1] = -1;
            fputs("LIVE_COMPILE_HELD_SNAPSHOT\\n", stderr);
            if (checkpoint_span_enabled)
                checkpoint_span_line("prefix", checkpoint_launch, checkpoint_demand);
            return reject_checker_worker(false);
        }
        if (peer_at_demand) peer_producer_complete();''')
args.output.write_text(source)
