#!/usr/bin/env python3
"""Supply a stable global root list at one ordered body boundary."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static int stream_owner_fd[2];', '''static int stream_owner_fd[2];
typedef struct {
    int64_t symbol, producer, consumer, inserted;
    size_t count;
    struct { int32_t root, kind; } rows[32];
} RootInput;
static RootInput *root_input;
static int root_signal[2];
static void transfer_root_input(int64_t tag, int64_t fn);''')
replace('''    if (!owner_direct || owned_side < 0) return false;
    int64_t lengths[O_COUNT];''', '''    if (!owner_direct || owned_side < 0) return false;
    if (root_input && owned_side == WORKER) transfer_root_input(tag, fn);
    int64_t lengths[O_COUNT];''')
replace('static void state_complete_maps(void) {', '''static void locate_inserted_roots(void) {
    if (!root_input || stream_stage != 1) return;
    SPARSE_REQUIRE(root_input->inserted >= 0);
    OwnedMap *map = &native_maps[O_ROOTS];
    OwnerRows heads = state.before[T_C_root_symbols], rows = state.before[T_C_roots];
    int64_t slot = root_input->symbol + 9;
    int64_t at = cell32(owner_row(heads, slot, 4), 0);
    int64_t value = -root_input->symbol - 10;
    bool *used = live_prior_usage(map);
    int64_t duplicate[sizeof root_input->rows / sizeof *root_input->rows];
    int32_t tail[sizeof root_input->rows / sizeof *root_input->rows];
    size_t duplicate_count = 0;
    for (size_t i = 0; i < root_input->count; ++i) {
        const uint8_t *row = owner_row(rows, at, 16);
        SPARSE_REQUIRE(cell32(row, 0) == value && cell32(row, 4) == root_input->rows[i].root &&
                       cell32(row, 8) == root_input->rows[i].kind);
        int64_t id = root_input->inserted + (int64_t)(root_input->count - i - 1);
        SPARSE_REQUIRE(id >= map->first && id < map->wlen && at >= map->first && at < map->plen);
        if (map->alias[id - map->first] != at) {
            SPARSE_REQUIRE(map->alias[id - map->first] < 0);
            if (used[at - map->first]) {
                // Both the forwarded input and its repeated construction
                // can name this ordered row. Verify the construction below.
                int64_t peer = map->first;
                while (peer < map->wlen && map->alias[peer - map->first] != at)
                    ++peer;
                SPARSE_REQUIRE(peer < map->wlen);
                const uint8_t *raw = state_worker_row(T_C_roots, peer, NULL);
                SPARSE_REQUIRE(raw && !memcmp(raw, row, 12));
                duplicate[duplicate_count] = peer;
                tail[duplicate_count++] = cell32(row, 12);
                map->alias[id - map->first] = at;
            } else {
                SPARSE_REQUIRE(live_alias(map, used, id, at));
            }
        }
        at = cell32(row, 12);
    }
    SPARSE_REQUIRE(at < 0);
    for (size_t i = 0; i < duplicate_count; ++i) {
        const uint8_t *raw = state_worker_row(T_C_roots, duplicate[i], NULL);
        SPARSE_REQUIRE(live_node_id(O_ROOTS, cell32(raw, 12)) == tail[i]);
    }
    if (duplicate_count)
        fprintf(stderr, "LIVE_ROOT_INPUT_COALESCED %zu\\n", duplicate_count);
    free(used);
}

static void state_complete_maps(void) {
    locate_inserted_roots();''')
replace('static void stream_prepare(GRef p) {', Path(__file__).with_name('root-input.c').read_text() +
        '\nstatic void stream_prepare(GRef p) {')
replace('''    independent_complete = getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") != NULL;
    char extra;''', '''    independent_complete = getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") != NULL;
    const char *input = getenv("GOOSE_NATIVE_CHECKPOINT_ROOT_INPUT");
    char extra;
    if (input) {
        SPARSE_REQUIRE(independent_complete);
        root_input = stream_mapping(sizeof *root_input);
        SPARSE_REQUIRE(sscanf(input, "%" SCNd64 ":%" SCNd64 ":%" SCNd64 "%c",
                             &root_input->symbol, &root_input->producer, &root_input->consumer, &extra) == 3);
        SPARSE_REQUIRE(root_input->symbol >= 0 && root_input->symbol < owned->base[O_SYMBOLS]);
        root_input->inserted = -1;
        SPARSE_REQUIRE(pipe(root_signal) == 0);
    }''')
replace('''    checkpoint_root = -1;
    native_owner_stage(WORKER);''', '''    checkpoint_root = -1;
    checkpoint_program = p;
    checkpoint_checker = c;
    if (root_input) SPARSE_REQUIRE(close(root_signal[1]) == 0);
    native_owner_stage(WORKER);''')
replace('''                stream_packet = NULL;
            } else {
                stream_detach(WORKER);''', '''                stream_packet = NULL;
                if (root_input) SPARSE_REQUIRE(close(root_signal[0]) == 0);
            } else {
                stream_detach(WORKER);''')
replace('''        owner_enter('P');
        stream_detach(PREDECESSOR);''', '''        if (root_input) SPARSE_REQUIRE(close(root_signal[0]) == 0 && close(root_signal[1]) == 0);
        owner_enter('P');
        stream_detach(PREDECESSOR);''')
args.output.write_text(s)
