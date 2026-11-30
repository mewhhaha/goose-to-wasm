#!/usr/bin/env python3
"""Report wider handoff gates and preserve the checker's lazy indexes."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('input', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('OWN_EVENTS = 8192, OWN_DEPTH = 512, OWN_SITES = 65536',
        'OWN_EVENTS = 32768, OWN_DEPTH = 512, OWN_SITES = 262144')
replace('SPARSE_CAP = 64 * 1024 * 1024, SPARSE_DIRTY = 32768',
        'SPARSE_CAP = 256 * 1024 * 1024, SPARSE_DIRTY = 65536')
replace('        if (policy == SPARSE_GUARD) SPARSE_REQUIRE(array.len == before->array.len);', '''
        if (policy == SPARSE_GUARD && array.len != before->array.len) {
            fprintf(stderr, "NATIVE_PACKET_GUARD %zu %" PRId64 " %" PRId64 "\\n",
                    i, before->array.len, array.len);
            _exit(83);
        }''')
replace('''static void native_owner_demand(GRef p, GRef c) {
    if (!owned)
        return;''', '''static bool native_owner_demand(GRef p, GRef c) {
    if (!owned)
        return true;''')
replace("    assert(n == 1 && marker == 'W');", "    if (n != 1 || marker != 'W') return false;")
replace('''    free(pairs);
    owned_side = -1;
}
static void native_owner_close''', '''    free(pairs);
    owned_side = -1;
    return true;
}
static void native_owner_close''')
replace('        native_owner_demand(p, c);', '''
        if (!native_owner_demand(p, c)) {
            int status;
            pid_t worker;
            do { worker = waitpid(look_state.pid, &status, 0); } while (worker < 0 && errno == EINTR);
            assert(worker == look_state.pid);
            fprintf(stderr, "NATIVE_WORKER_REJECTED %d %d\\n",
                    WIFEXITED(status) ? WEXITSTATUS(status) : -1,
                    WIFSIGNALED(status) ? WTERMSIG(status) : 0);
            if (native_shared) {
                close(native_signals[0]);
                native_close();
            }
            munmap(look_state.result, sizeof(LookWork));
            native_owner_close();
            peer_complete();
            owned_side = -1;
            owner_stop();
            look_state.pid = 0;
            look_state.enabled = 0;
            return 0;
        }''')
replace('''    while (types.len > cap) cap *= 2;
    StateRows index = state_size(T_P_type_buckets, 16, cap);
    StateRows links = state_size(T_P_type_links, 16, types.len);''', '''
    int64_t count = p->P_type_indexed;
    int64_t worker_indexed = native_shared->p.P_type_indexed;
    for (int64_t i = native_maps[O_TYPES].first; i < worker_indexed; i++) {
        int64_t id = live_node_id(O_TYPES, i);
        if (id >= count) count = id + 1;
    }
    SPARSE_REQUIRE(count <= types.len);
    while (count > cap) cap *= 2;
    StateRows index = state_size(T_P_type_buckets, 16, cap);
    StateRows links = state_size(T_P_type_links, 16, count);''')
replace('    for (int64_t i = extend ? p->P_type_indexed : 0; i < types.len; i++) {',
        '    for (int64_t i = extend ? p->P_type_indexed : 0; i < count; i++) {')
replace('    p->P_type_indexed = types.len;', '    p->P_type_indexed = count;')
point = 'static void state_spec_index(void) {'
rehash = Path(__file__).with_name('specialization-hash.c').read_text()
replace(point, rehash + '\n' + point + '\n    state_rehash_specializations();')
replace('        SPARSE_REQUIRE(!memcmp(live_append(local_types, at), owner_row(types, bt, 173), 173));', '''
        const uint8_t *raw_w = live_append(local_types, at), *raw_p = owner_row(types, bt, 173);
        if (memcmp(raw_w, raw_p, 173)) {
            fprintf(stderr, "LIVE_BUILTIN_TYPE %" PRIu32 " %" PRId64 " %" PRId64, slot, at, bt);
            for (size_t f = 0; f < 173; f++)
                if (raw_w[f] != raw_p[f]) fprintf(stderr, " %zu:%u:%u", f, raw_w[f], raw_p[f]);
            fputc('\\n', stderr);
            abort();
        }''')
args.output.write_text(source)
