#!/usr/bin/env python3
"""Compare the prospective replay with an ordinary body check and time both paths."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('oracle', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(a, b):
    global source
    if source.count(a) != 1:
        raise ValueError(f'expected one match for {a}')
    source = source.replace(a, b)


replace('static bool replay_install;', '''static bool replay_install, replay_staged_ok, replay_installed, replay_timing;
static uint64_t replay_checked_start;''')
replace('''    const char *mode = getenv("GOOSE_NATIVE_REVERSE_REPLAY");''',
        '''    replay_timing = getenv("GOOSE_NATIVE_REVERSE_TIMING") != NULL;
    const char *mode = getenv("GOOSE_NATIVE_REVERSE_REPLAY");''')
replace('''    replay_staged->first_child = replay_event_ref(pack->first_child, delta);''',
        '''    replay_staged->root = root;
    replay_staged->sites_at = owned->sites;
    replay_staged->first_child = replay_event_ref(pack->first_child, delta);''')
replace('''    if (fn != 441229 || !replay_packet || !reverse_slice_enabled || !owned ||
        owned_side != WORKER || stream_stage != 1 || reverse_role() != 1)
        return false;
    uint64_t start = delta_ns();''',
        '''    if (fn != 441229 || !owned || owned_side != WORKER || stream_stage != 1 || reverse_role() != 1)
        return false;
    uint64_t start = delta_ns();
    if (!replay_packet) {
        if (replay_timing) replay_checked_start = start;
        return false;
    }
    replay_staged_ok = false;''')
replace('''    if (!__atomic_load_n(&sender->ready, __ATOMIC_ACQUIRE) ||
        !replay_prepare(p, c, sender, at) || !replay_install)
        return false;''',
        '''    replay_staged_ok = __atomic_load_n(&sender->ready, __ATOMIC_ACQUIRE) &&
                       replay_prepare(p, c, sender, at);
    if (!replay_staged_ok || !replay_install) {
        if (replay_timing) replay_checked_start = delta_ns();
        return false;
    }
    uint64_t staged = delta_ns();''')
replace('''    replay_commit_tables(p, c);
    OwnerRows direct''',
        '''    replay_commit_tables(p, c);
    uint64_t rows = delta_ns();
    OwnerRows direct''')
replace('''    replay_commit_tape();
    native_owner_frame_fast(2, fn, c);''',
        r'''    replay_commit_tape();
    replay_installed = true;
    native_owner_frame_fast(2, fn, c);
    replay_installed = false;
    uint64_t end = delta_ns();
    fprintf(stderr, "LIVE_REPLAY_PHASES %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
            staged - start, rows - staged, end - rows);''')
replace('static int reverse_role(void) {',
        '''static bool replay_check_exit(GRef p, GRef c, const OwnedEvent *event);
static bool replay_capture_slice(void);
static int reverse_role(void) {''')
replace('''    if (role < 0) return;
    if (role == 1) {
        reverse_verify_specs''',
        '''    if (role < 0) return;
    if (role == 1 && replay_check_exit(checkpoint_program, checkpoint_checker, event)) return;
    if (!replay_capture_slice()) return;
    if (role == 1) {
        reverse_verify_specs''')
marker = 'static bool replay_skip_body(GRef p, GRef c, int64_t fn) {'
replace(marker, args.oracle.read_text() + '''
static bool replay_capture_slice(void) {
    return replay_packet || reverse_node_patch || getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS");
}
''' + marker)
replace('''    reverse_slice_enabled = reverse_node_patch || getenv''',
        '''    reverse_slice_enabled = replay_timing || reverse_node_patch || getenv''')
args.output.write_text(source)
