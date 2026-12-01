#!/usr/bin/env python3
"""Measure a standalone check of the four-row root producer at the common cut."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--probe-only', action='store_true')
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('static void stream_reap(void) {',
        r'''static pid_t root_probe_worker;
static void reap_root_probe(void) {
    if (root_probe_worker > 0) {
        int status;
        pid_t got;
        do { got = waitpid(root_probe_worker, &status, 0); } while (got < 0 && errno == EINTR);
        SPARSE_REQUIRE(got == root_probe_worker);
        fprintf(stderr, "LIVE_EARLY_ROOT_EXIT %d\n", status);
        root_probe_worker = 0;
    }
}
static void stream_reap(void) {
    reap_root_probe();''')
replace('static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,\n                         LeaseCheck check) {',
        r'''static void probe_early_root(int64_t base, GRef p, GRef c, LeaseCheck check) {
    if (!three_checkpoints || !getenv("GOOSE_NATIVE_EARLY_ROOT_PROBE")) return;
    uint64_t launch = delta_ns();
    root_probe_worker = fork();
    SPARSE_REQUIRE(root_probe_worker >= 0);
    if (root_probe_worker > 0) return;

    look_state.enabled = 0;
    root_scopes = NULL;
    root_scope_count = 0;
    const int64_t key = -root_input->symbol - 10;
    const int64_t target = root_input->producer;
    const int64_t errors = owner_table(p, c, T_P_diagnostics).len;
    const int64_t warnings = owner_table(p, c, T_P_warnings).len;
    SPARSE_REQUIRE(prepare_root_head(c, key) < 0);
    uint64_t started = delta_ns();
    check(base, p, c, target);
    uint64_t finished = delta_ns();
    OwnerRows roots = prepare_roots(c);
    int64_t at = prepare_root_head(c, key);
    fprintf(stderr, "LIVE_EARLY_ROOT_PROBE %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64 "\n",
            launch, started, finished, owner_table(p, c, T_P_diagnostics).len - errors,
            owner_table(p, c, T_P_warnings).len - warnings);
    for (size_t i = 0; at >= 0; ++i) {
        SPARSE_REQUIRE(i < 32);
        const uint8_t *row = owner_row(roots, at, 16);
        SPARSE_REQUIRE(cell32(row, 0) == key && cell32(row, 4) >= 0 &&
                       cell32(row, 4) < owned->base[O_SYMBOLS]);
        fprintf(stderr, "LIVE_EARLY_ROOT_ROW %d %d\n", cell32(row, 4), cell32(row, 8));
        at = cell32(row, 12);
    }
    _exit(0);
}

static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,
                         LeaseCheck check) {''')
replace('''        arena_make_private();
        const char *dual_plan''',
        '''        arena_make_private();
        probe_early_root(base, p, c, check);
        const char *dual_plan''')
replace('''    root_input->count = count;
    if (prepare_init_input)''',
        r'''    root_input->count = count;
    if (getenv("GOOSE_NATIVE_EARLY_ROOT_PROBE"))
        for (size_t i = 0; i < count; ++i)
            fprintf(stderr, "LIVE_ORDERED_ROOT_ROW %d %d\n",
                    root_input->rows[i].root, root_input->rows[i].kind);
    if (prepare_init_input)''')
replace('    if (node == look_state.demand && look_state.pid > 0) {',
        '''    if (node == look_state.demand && look_state.pid > 0) {
        reap_root_probe();''')
if args.probe_only:
    replace('static void reap_root_probe(void) {', 'static void stream_reap(void) {')
    replace('}\nstatic void stream_reap(void) {\n    reap_root_probe();', '')
    replace('    if (node == look_state.demand && look_state.pid > 0) {\n        reap_root_probe();',
            '    if (node == look_state.demand && look_state.pid > 0) {')
args.output.write_text(source)
