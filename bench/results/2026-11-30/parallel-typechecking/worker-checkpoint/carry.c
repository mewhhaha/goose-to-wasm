#define CHECKPOINT_MAP_MAGIC INT64_C(0x474f4f5345475250)
static FILE *checkpoint_map_input;

static bool carry_domain(int domain) {
    switch (domain) {
    case O_NODES: case O_TYPES: case O_SYMBOLS: case O_SCOPES:
    case O_TOKENS: case O_EFFECTS: case O_FRAMES: case O_SPECS:
    case O_BINDINGS: case O_OPERATIONS: case O_ROOTS: case O_RETURNS:
    case O_SYNTAX: case O_ENVS: case O_EXTRAS:
        return true;
    default:
        return false;
    }
}

static void open_checkpoint_map(void) {
    const char *name = getenv("GOOSE_NATIVE_CHECKPOINT_LOAD");
    if (!name) return;
    assert(checkpoint_stop >= 0);
    checkpoint_map_input = fopen(name, "rb");
    assert(checkpoint_map_input);
    int64_t head[4];
    assert(fread(head, sizeof head, 1, checkpoint_map_input) == 1);
    assert(head[0] == CHECKPOINT_MAP_MAGIC && head[1] == O_COUNT &&
           head[2] == checkpoint_root && head[3] != checkpoint_stop);
}

static void seed_checkpoint_map(OwnedMap *map, int domain, bool *used) {
    if (!checkpoint_map_input) return;
    int64_t run[3];
    assert(fread(run, sizeof run, 1, checkpoint_map_input) == 1);
    assert(run[0] == domain && run[1] == map->first && run[2] >= 0 &&
           run[2] <= map->wlen - map->first && (!run[2] || carry_domain(domain)));
    size_t count = (size_t)run[2];
    if (!count) return;
    assert(fread(map->alias, sizeof *map->alias, count, checkpoint_map_input) == count);
    for (size_t i = 0; i < count; ++i) {
        int64_t pos = map->alias[i];
        assert(pos >= map->first && pos < map->plen && !used[pos - map->first]);
        used[pos - map->first] = true;
    }
    fprintf(stderr, "LIVE_CHECKPOINT_MAP_SEEDED %d %zu\n", domain, count);
}
