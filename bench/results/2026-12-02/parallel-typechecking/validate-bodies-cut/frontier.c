/* Capture the result summary of the two inherited active declarations. */
enum { FRONTIER_COUNT = 2 };
static const int64_t frontier_functions[FRONTIER_COUNT] = {324154, 323879};
static bool frontier_enabled;
static uint64_t frontier_start;

static void frontier_report(const char *event, GRef p, GRef c, int64_t fn) {
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const OwnerRows types = owner_table(p, c, T_P_types);
    const OwnerRows effects = owner_table(p, c, T_C_effects);
    const OwnerRows lists = owner_table(p, c, T_C_effect_lists);
    const OwnerRows roots = owner_table(p, c, T_C_return_root_lists);
    const OwnerRows envs = owner_table(p, c, T_C_environment_heads);
    const uint8_t *node = owner_row(nodes, fn, 64);
    const int64_t type = cell32(node, 48);
    int64_t at = fn < lists.len ? cell64(owner_row(lists, fn, 20), 0) : -1;
    size_t count = 0, inherited = 0;
    uint64_t digest = UINT64_C(1469598103934665603);
    while (at >= 0) {
        SPARSE_REQUIRE(at < effects.len && count < (size_t)effects.len);
        const uint8_t *row = owner_row(effects, at, 32);
        const int64_t root = cell64(row, 8);
        inherited += root >= 0 && root < owned->base[O_SYMBOLS];
        digest = (digest ^ (uint64_t)root) * UINT64_C(1099511628211);
        digest = (digest ^ (uint64_t)cell64(row, 16)) * UINT64_C(1099511628211);
        ++count;
        at = cell64(row, 24);
    }
    const int64_t result = type >= 0 && type < types.len ?
        cell64(owner_row(types, type, 173), 8) : -1;
    int64_t returns = fn < roots.len ? cell64(owner_row(roots, fn, 20), 0) : 0;
    int64_t environment = fn < envs.len ? cell64(owner_row(envs, fn, 8), 0) : -1;
    fprintf(stderr, "LIVE_FRONTIER_%s %" PRId64 " %" PRIu64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId32 " %zu %zu %" PRId64 " %" PRId64 " %016" PRIx64 "\n",
            event, fn, delta_ns() - frontier_start, cell64(node, 8), type, result,
            cell32(node, 52), count, inherited, returns, environment, digest);
}

static void frontier_begin(GRef p, GRef c, int64_t call) {
    if (call != 635492 || !getenv("GOOSE_EARLY_FRONTIER_TRACE")) return;
    frontier_enabled = true;
    frontier_start = delta_ns();
    for (size_t i = 0; i < FRONTIER_COUNT; ++i)
        frontier_report("LAUNCH", p, c, frontier_functions[i]);
}

static void frontier_finish(GRef p, GRef c, int64_t fn) {
    if (!frontier_enabled || delta_child || owned_side != PREDECESSOR) return;
    for (size_t i = 0; i < FRONTIER_COUNT; ++i) {
        if (fn == frontier_functions[i])
            frontier_report("RETURN", p, c, fn);
    }
}
