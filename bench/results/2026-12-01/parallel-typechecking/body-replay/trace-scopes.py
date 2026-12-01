#!/usr/bin/env python3
"""Locate the first changed frame-list head around the replayed join."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(a, b):
    global source
    if source.count(a) != 1:
        raise ValueError(f'expected one match for {a}')
    source = source.replace(a, b)


replace('static bool replay_check_exit(GRef p, GRef c, const OwnedEvent *event) {',
        r'''static const char *replay_scope_trace;

static void replay_scope_view(const char *point, OwnerRows scopes, OwnerRows vars) {
    if (!replay_scope_trace) return;
    if (strstr(replay_scope_trace, "hash")) {
        uint64_t hash = UINT64_C(0xa6c7069127281546);
        for (int64_t i = 0; i < scopes.len; i++) {
            const uint8_t *row = owner_row(scopes, i, 94);
            for (size_t j = 0; j < 94; j++) hash = (hash ^ row[j]) * UINT64_C(1099511628211);
        }
        fprintf(stderr, "LIVE_REPLAY_SCOPE_HASH %s %" PRId64 " %" PRId64 " %016" PRIx64 "\n",
                point, stream_target, scopes.len, hash);
    }
    for (int i = 5230; i <= 5310 && i < scopes.len; i++) {
        const uint8_t *scope = owner_row(scopes, i, 94);
        int64_t head = cell64(scope, 40);
        fprintf(stderr, "LIVE_REPLAY_SCOPE %s %" PRId64 " %d %" PRId64 " %" PRId64 " %" PRId64 "\n",
                point, stream_target, i, head, cell64(scope, 8), cell64(scope, 32));
    }
}

static void replay_read_scopes(const char *point, GRef p, GRef c) {
    if (replay_scope_trace)
        replay_scope_view(point, owner_table(p, c, T_C_scopes), owner_table(p, c, T_C_variables));
}

static bool replay_check_exit(GRef p, GRef c, const OwnedEvent *event) {
    replay_read_scopes("body-return", p, c);''')
replace('''    replay_init();
    reverse_slice_enabled''',
        '''    replay_init();
    replay_scope_trace = getenv("GOOSE_NATIVE_REVERSE_SCOPE_TRACE");
    reverse_slice_enabled''')
replace('''    native_finish(checkpoint_program, checkpoint_checker);
    if (worker_access_stage >= 0)''',
        '''    replay_read_scopes("worker-boundary", checkpoint_program, checkpoint_checker);
    native_finish(checkpoint_program, checkpoint_checker);
    if (worker_access_stage >= 0)''')
replace('''                state_project();
                if (reverse_slice_enabled''',
        '''                state_project();
                if (replay_scope_trace) {
                    const StateRows scope = state_view(T_C_scopes);
                    const StateRows vars = state_view(T_C_variables);
                    replay_scope_view("projected-boundary", (OwnerRows){scope.data, scope.len, scope.width},
                                      (OwnerRows){vars.data, vars.len, vars.width});
                }
                if (reverse_slice_enabled''')
args.output.write_text(source)
