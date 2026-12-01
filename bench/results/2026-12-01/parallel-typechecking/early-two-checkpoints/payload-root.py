#!/usr/bin/env python3
"""Forward the coordinator's payload root to the intermediate streamed trial."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('static GRef root_trace_program;', r'''
static GRef root_trace_program;
enum { PAYLOAD_LINKS = 2402, PAYLOAD_REMEMBER = 393958, PAYLOAD_RELEASE = 393949 };
typedef struct {
    sem_t ready;
    int32_t row[4];
    int64_t ordered, worker;
} PayloadRoot;
static PayloadRoot *payload_root;
static void forward_payload_root(GRef c, int64_t tag, int64_t fn);''')
replace('''    trace_payload_root(c, tag, fn);
    prepare_root_boundary(c, tag, fn, false);''','''    forward_payload_root(c, tag, fn);
    trace_payload_root(c, tag, fn);
    prepare_root_boundary(c, tag, fn, false);''')
replace('static void state_complete_maps(void) {', r'''
static void alias_payload_root(void) {
    if (!payload_root || stream_stage != 0) return;
    OwnedMap *map = &native_maps[O_ROOTS];
    const int64_t ordered = payload_root->ordered, worker = payload_root->worker;
    SPARSE_REQUIRE(worker >= map->first && worker < map->wlen && ordered >= map->first && ordered < map->plen);
    const uint8_t *a = live_append(live_appends(T_C_roots), worker);
    const uint8_t *b = owner_row(state.before[T_C_roots], ordered, 16);
    SPARSE_REQUIRE(!memcmp(a, payload_root->row, sizeof payload_root->row) &&
                   !memcmp(a, b, sizeof payload_root->row));
    bool *used = live_prior_usage(map);
    live_alias(map, used, worker, ordered);
    free(used);
    fprintf(stderr, "LIVE_PAYLOAD_ROOT_VERIFIED %" PRId64 " %" PRId64 "\n", worker, ordered);
}

static void state_complete_maps(void) {
    alias_payload_root();''')
replace('static void receive_root_input(void) {', r'''
static void forward_payload_root(GRef c, int64_t tag, int64_t fn) {
    if (!payload_root || stream_stage != 0 || !((owned_side == PREDECESSOR && tag == 2 && fn == PAYLOAD_REMEMBER) ||
                                               (owned_side == WORKER && tag == 1 && fn == PAYLOAD_RELEASE))) return;
    const GRef p = root_trace_program;
    const int64_t slot = PAYLOAD_LINKS + 9;
    const OwnerRows heads = owner_table(p, c, T_C_root_symbols);
    const OwnerRows roots = owner_table(p, c, T_C_roots);
    SPARSE_REQUIRE(slot < heads.len);
    const int32_t current = cell32(owner_row(heads, slot, 4), 0);
    if (owned_side == PREDECESSOR) {
        SPARSE_REQUIRE(payload_root->ordered == -1 && current >= 0);
        memcpy(payload_root->row, owner_row(roots, current, 16), sizeof payload_root->row);
        SPARSE_REQUIRE(payload_root->row[0] == -PAYLOAD_LINKS - 10 && payload_root->row[1] == 17710 &&
                       payload_root->row[2] == 0 && payload_root->row[3] == -1);
        payload_root->ordered = current;
        SPARSE_REQUIRE(sem_post(&payload_root->ready) == 0);
        fprintf(stderr, "LIVE_PAYLOAD_ROOT_PUBLISH %d\n", current);
        return;
    }
    SPARSE_REQUIRE(current < 0 && payload_root->worker == -1);
    const uint64_t start = delta_ns();
    struct timespec deadline;
    SPARSE_REQUIRE(clock_gettime(CLOCK_REALTIME, &deadline) == 0);
    deadline.tv_sec++;
    int status;
    do { status = sem_timedwait(&payload_root->ready, &deadline); } while (status < 0 && errno == EINTR);
    if (status) _exit(86);
    const GRef list = delta_ref(g_address(p), g_address(c), T_C_roots);
    g_reserve(list, 3, -1, 0, 16, roots.len + 1);
    g_set_len(list, 3, -1, 0, roots.len + 1);
    const OwnerRows extended = owner_table(p, c, T_C_roots);
    int32_t id = (int32_t)roots.len;
    memcpy((uint8_t *)owner_row(extended, id, 16), payload_root->row, sizeof payload_root->row);
    memcpy((uint8_t *)owner_row(heads, slot, 4), &id, sizeof id);
    payload_root->worker = id;
    fprintf(stderr, "LIVE_PAYLOAD_ROOT_RECEIVE %d %" PRIu64 "\n", id, delta_ns() - start);
}

static void receive_root_input(void) {''')
replace('''        stream_prepare(p);
        prefix_part("metadata");''',r'''        stream_prepare(p);
        if (getenv("GOOSE_NATIVE_PAYLOAD_FIRST_ROOT")) {
            SPARSE_REQUIRE(node == 9721 && install_mode == 1 && !independent_complete &&
                           stream_packet && checkpoint_stop == 1028193 && stream_target == 1037136);
            payload_root = stream_mapping(sizeof *payload_root);
            payload_root->ordered = payload_root->worker = -1;
            SPARSE_REQUIRE(sem_init(&payload_root->ready, 1, 0) == 0);
        }
        prefix_part("metadata");''')
args.output.write_text(source)
