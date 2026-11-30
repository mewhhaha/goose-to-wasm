#!/usr/bin/env python3
"""Keep one checker worker running through two ordered publication points."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()
here = Path(__file__).resolve().parent


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static int32_t checkpoint_entry = -1;', '''static int32_t checkpoint_entry = -1;
static int64_t stream_demand = -1, stream_target = -1;
static int stream_stage;
static OwnedHandoff *stream_owners;
static int stream_owner_fd[2];''')
replace('static FILE *checkpoint_map_input;', '''static FILE *checkpoint_map_input;
static OwnedMap stream_map[O_COUNT];''')
replace('    if (!checkpoint_map_input) return;\n    int64_t run[3];', '''    if (stream_stage == 1 && stream_map[domain].alias) {
        OwnedMap before = stream_map[domain];
        assert(carry_domain(domain) && before.first == map->first && before.wlen <= map->wlen);
        size_t count = (size_t)(before.wlen - before.first);
        memcpy(map->alias, before.alias, count * sizeof *map->alias);
        checkpoint_seeded[domain] = count;
        for (size_t i = 0; i < count; ++i) {
            int64_t pos = map->alias[i];
            assert(pos >= map->first && pos < map->plen && !used[pos - map->first]);
            used[pos - map->first] = true;
        }
        fprintf(stderr, "LIVE_CHECKPOINT_MAP_SEEDED %d %zu\\n", domain, count);
        return;
    }
    if (!checkpoint_map_input) return;
    int64_t run[3];''')
replace('static SparseExchange *native_shared;', '''static SparseExchange *native_shared, *stream_packet;
static int stream_packet_fd[2];''')
replace('    size_t start = append_window[table].start, capacity = append_window[table].capacity;',
        '''    // Packet one owns a snapshot. The running worker keeps its writable appends.
    if (stream_target >= 0 && stream_stage == 0) return false;
    size_t start = append_window[table].start, capacity = append_window[table].capacity;''')
replace('    shared_appends_close();\n    munmap(native_shared, sizeof *native_shared);',
        '''    if (!stream_packet) shared_appends_close();
    munmap(native_shared, sizeof *native_shared);''')
replace('static void state_begin(GRef p, GRef c) {\n    if (!install_mode) return;',
        '''static void state_begin(GRef p, GRef c) {
    if (!install_mode) return;
    memset(&state, 0, sizeof state);
    memset(map_complete, 0, sizeof map_complete);''')
replace('static void checkpoint_schedule(GRef p) {', (here / 'stream.c').read_text() +
        '\nstatic void checkpoint_schedule(GRef p) {')
replace('    LookWork *work = look_state.result;\n    work->ended = delta_ns();',
        '''    LookWork *work = look_state.result;
    if (stream_target >= 0) {
        work->began = stream_work.began;
        work->caller = stream_work.caller;
        memcpy(work->before, stream_work.before, sizeof work->before);
    }
    work->ended = delta_ns();''')
replace('    native_finish(checkpoint_program, checkpoint_checker);\n    native_owner_finish(checkpoint_program, checkpoint_checker, WORKER);\n    _exit(0);',
        '''    native_finish(checkpoint_program, checkpoint_checker);
    if (stream_packet) stream_snapshot(checkpoint_program, checkpoint_checker, WORKER);
    native_owner_finish(checkpoint_program, checkpoint_checker, WORKER);
    if (stream_packet) {
        stream_next(WORKER);
        return;
    }
    _exit(0);''')
replace('        native_start(p, c);\n        g_cpool_shutdown();',
        '''        native_start(p, c);
        stream_prepare(p);
        g_cpool_shutdown();''')
replace("            owner_enter('W');\n            native_owner_stage(WORKER);",
        """            owner_enter('W');
            stream_detach(WORKER);
            native_owner_stage(WORKER);""")
replace('                look_check(base, p, c, checkpoint_root, check, look_state.result);',
        '''                look_check(base, p, c, checkpoint_root, check,
                           stream_target >= 0 ? &stream_work : look_state.result);''')
replace("        owner_enter('P');\n        native_owner_stage(PREDECESSOR);",
        """        owner_enter('P');
        stream_detach(PREDECESSOR);
        if (stream_target >= 0) SPARSE_REQUIRE(atexit(stream_reap) == 0);
        native_owner_stage(PREDECESSOR);""")
replace('        if (native_shared) native_shared->demand = delta_ns();\n\n        if (!native_owner_demand(p, c)) {',
        '''        if (native_shared) native_shared->demand = delta_ns();
        if (stream_packet) stream_snapshot(p, c, PREDECESSOR);

        if (!native_owner_demand(p, c)) {''')
replace('            if (native_shared) {\n                close(native_signals[0]);',
        '''            stream_discard();
            if (native_shared) {
                close(native_signals[0]);''')
replace("        owner_stop();\n        int status;",
        '''        owner_stop();
        if (stream_target >= 0)
            fprintf(stderr, "LIVE_STREAM_ACCEPT %d %" PRId64 " %d\\n",
                    stream_stage, target, install_mode == 2);
        if (stream_packet) {
            stream_accept_first(p, c);
            stream_next(PREDECESSOR);
            if (getenv("GOOSE_NATIVE_CHECKPOINT_AUDIT_SECOND")) install_mode = 1;
            return -1;
        }
        int status;''')
replace('        if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();',
        '''        if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        look_state.pid = 0;
        stream_forget_map();''')
args.output.write_text(s)
