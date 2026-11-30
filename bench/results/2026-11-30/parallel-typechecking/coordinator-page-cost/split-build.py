#!/usr/bin/env python3
"""Rebuild the checker prefix independently in a process forked earlier."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


point = 'GRef g_v1193=g_ref(&g_s14852);\ng_fn16410(g_base+30,g_v1193);'
replace(point, point + '\n    split_launch(1);')
point = 'g_fn156270(g_base+30,g_v1276,g_v1277);'
replace(point, '    split_launch(2);\n' + point + '\n    split_end();')
point = 'G_L6916 g_t5 g_fn6916(int64_t g_base,g_t3322 g_s14556,g_t3348 g_s14557) {'
replace(point, 'static void split_launch(int phase);\nstatic void split_end(void);\n' + point)
point = 'static int owned_fd[2], owned_side = -1;'
replace(point, point + '\nstatic bool split_prefix, split_worker;')
point = '    int64_t base[O_COUNT];\n} OwnedHandoff;'
replace(point, '    int64_t base[O_COUNT], worker_base[O_COUNT];\n} OwnedHandoff;')
replace('''static void native_owner_open(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_OWNERSHIP"))
        return;
    assert(!owned);
    owned = mmap(NULL, sizeof *owned, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    assert(owned != MAP_FAILED && pipe(owned_fd) == 0);
    owned_start = delta_ns();
    owner_lengths(p, c, owned->base);''', '''static void owner_allocate(void) {
    assert(!owned);
    owned = mmap(NULL, sizeof *owned, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    assert(owned != MAP_FAILED && pipe(owned_fd) == 0);
}

static void native_owner_open(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_OWNERSHIP")) return;
    if (!split_prefix) owner_allocate();
    owned_start = delta_ns();
    owner_lengths(p, c, split_worker ? owned->worker_base : owned->base);''')
replace('    close(owned_fd[side == WORKER ? 0 : 1]);',
        '    if (!split_prefix) close(owned_fd[side == WORKER ? 0 : 1]);')
replace('    t->key_count = owner_keys(&state, owned->base, t->keys);',
        '    t->key_count = owner_keys(&state, split_worker ? owned->worker_base : owned->base, t->keys);')
point = "    if (n != 1 || marker != 'W') return false;"
replace(point, point + '''
    if (split_prefix && memcmp(owned->base, owned->worker_base, sizeof owned->base)) {
        fputs("NATIVE_SPLIT_BASE_MISMATCH\\n", stderr);
        return false;
    }''')
point = '    size_t snapshot_batches, snapshot_polled;'
replace(point, point + '''
    uint64_t split_worker_at;
    int64_t split_shape[SIDES][DELTA_TABLES][3];''')
point = 'static void native_start(GRef p_ref, GRef c_ref) {'
replace(point, '''static void native_allocate(void) {
    native_shared = mmap(NULL, sizeof *native_shared, PROT_READ | PROT_WRITE,
                         MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(native_shared != MAP_FAILED && pipe(native_signals) == 0);
}

''' + point)
replace('''    native_shared = mmap(NULL, sizeof *native_shared, PROT_READ | PROT_WRITE,
                         MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(native_shared != MAP_FAILED);
    native_shared->launch = delta_ns();''',
        '''    if (!split_prefix) native_allocate();
    if (split_worker) native_shared->split_worker_at = delta_ns();
    else native_shared->launch = delta_ns();''')
replace('    native_shared->edge[0] = -1;', '    if (!split_prefix || split_worker) native_shared->edge[0] = -1;')
replace('    SPARSE_REQUIRE(pipe(native_signals) == 0);\n', '')
point = '        sparse_before[i] = meta;'
replace(point, point + '''
        if (split_prefix) {
            int64_t *shape = native_shared->split_shape[split_worker ? WORKER : PREDECESSOR][i];
            shape[0] = meta.array.len;
            shape[1] = meta.width;
            shape[2] = meta.watch;
        }''')
replace('    close(native_signals[0]);\n    native_shared->protection_start',
        '    if (!split_prefix) close(native_signals[0]);\n    native_shared->protection_start')
replace('    if (native_shared) close(native_signals[1]);',
        '    if (native_shared && !split_prefix) close(native_signals[1]);')
point = 'static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,'
replace(point, Path(__file__).with_name('split.c').read_text() + '\n' + point)
replace('''        void *memory = mmap(NULL, sizeof(LookWork), PROT_READ | PROT_WRITE,
                            MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        if (memory == MAP_FAILED) abort();
        look_state.result = memory;''',
        '''        if (!split_prefix) {
            void *memory = mmap(NULL, sizeof(LookWork), PROT_READ | PROT_WRITE,
                                MAP_SHARED | MAP_ANONYMOUS, -1, 0);
            SPARSE_REQUIRE(memory != MAP_FAILED);
            look_state.result = memory;
        }''')
point = '    owner_allocate();\n    native_allocate();\n    g_cpool_shutdown();'
replace(point, '''    owner_allocate();
    native_allocate();
    look_state.result = mmap(NULL, sizeof(LookWork), PROT_READ | PROT_WRITE,
                             MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(look_state.result != MAP_FAILED);
    g_cpool_shutdown();''')
replace('''        g_cpool_shutdown();
        look_state.pid = fork();
        if (look_state.pid < 0) abort();
        if (look_state.pid == 0) {''',
        '''        if (!split_prefix) {
            g_cpool_shutdown();
            look_state.pid = fork();
            if (look_state.pid < 0) abort();
        }
        if (look_state.pid == 0) {''')
point = '        if (!native_owner_demand(p, c)) {'
replace(point, '''        bool matched = native_owner_demand(p, c);
        if (matched && split_prefix && memcmp(native_shared->split_shape[WORKER],
                                              native_shared->split_shape[PREDECESSOR],
                                              sizeof native_shared->split_shape[WORKER])) {
            fputs("NATIVE_SPLIT_SHAPE_MISMATCH\\n", stderr);
            matched = false;
        }
        if (!matched) {''')
point = '            report_packet();'
replace(point, '            if (split_prefix) split_report();\n' + point)
point = '        if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();'
replace(point, point + '\n        look_state.pid = 0;')
replace('    fprintf(stderr,"NATIVE_PACKET %zu %zu %zu %zu %" PRIu64 " %" PRIu64',
        '    fprintf(stderr,"NATIVE_PACKET %zu %zu %zu %zu %" PRId64 " %" PRIu64')
replace('            native_shared->protection_start-native_shared->launch,',
        '            (int64_t)native_shared->protection_start - (int64_t)native_shared->launch,')
args.output.write_text(source)
