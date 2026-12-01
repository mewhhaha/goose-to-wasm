#define CHECK_BATCH_LIMIT 128
static int64_t checks_to_batch[CHECK_BATCH_LIMIT];
static size_t check_batch_count;
static uint8_t *check_batch_slots;
static bool check_batch_recorded[CHECK_BATCH_LIMIT];

typedef struct {
    uint64_t start;
    int64_t specs, types, effects, nodes, symbols, diagnostics, warnings, active;
} CheckBatchSample;

static void check_batch_configure(GRef p, GRef c) {
    const char *path = getenv("GOOSE_ENGINE_BATCH_FILE");
    if (!path) return;
    FILE *file = fopen(path, "r");
    SPARSE_REQUIRE(file);
    const size_t count = (size_t)owner_table(p, c, T_P_nodes).len;
    check_batch_slots = calloc(count, 1);
    SPARSE_REQUIRE(check_batch_slots);
    int status;
    int64_t id;
    while ((status = fscanf(file, "%" SCNd64, &id)) == 1) {
        SPARSE_REQUIRE(check_batch_count < CHECK_BATCH_LIMIT && id >= 0 && (size_t)id < count);
        SPARSE_REQUIRE(check_batch_slots[id] == 0);
        check_batch_slots[id] = (uint8_t)(check_batch_count + 1);
        checks_to_batch[check_batch_count++] = id;
    }
    SPARSE_REQUIRE(status == EOF && !ferror(file) && check_batch_count > 0);
    SPARSE_REQUIRE(fclose(file) == 0);
}

static CheckBatchSample check_batch_snapshot(GRef p, GRef c) {
    return (CheckBatchSample){
        .start = delta_ns(), .specs = resume_spec_count(p, c),
        .types = owner_table(p, c, T_P_types).len, .effects = owner_table(p, c, T_C_effects).len,
        .nodes = owner_table(p, c, T_P_nodes).len, .symbols = owner_table(p, c, T_P_symbols).len,
        .diagnostics = owner_table(p, c, T_P_diagnostics).len,
        .warnings = owner_table(p, c, T_P_warnings).len,
        .active = ((const DeltaChecker *)g_address(c))->C_function_node,
    };
}

static void check_batch_note(GRef p, GRef c, int64_t fn, CheckBatchSample before) {
    const CheckBatchSample after = check_batch_snapshot(p, c);
    const g_t17 syntax = look_node((DeltaProgram *)g_address(p), fn);
    char line[512];
    int length = snprintf(line, sizeof line,
        "LIVE_ENGINE_LANE_BATCH %d %" PRId64 " %" PRIu64 " %" PRIu64 " %" PRId64
        " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
        " %" PRId64 " %" PRId32 " %" PRId64 "\n",
        engine_side, fn, before.start, after.start, after.specs - before.specs,
        after.types - before.types, after.effects - before.effects, after.nodes - before.nodes,
        after.symbols - before.symbols, after.diagnostics - before.diagnostics,
        after.warnings - before.warnings, before.active, syntax.f10, syntax.f1);
    SPARSE_REQUIRE(length > 0 && (size_t)length < sizeof line &&
                   write(STDERR_FILENO, line, (size_t)length) == length);
}

static bool check_batch_selected(int64_t fn) {
    if (!check_batch_slots || fn < 0 || fn >= engine_join->lengths[O_NODES]) return false;
    const uint8_t label = check_batch_slots[fn];
    if (label == 0 || check_batch_recorded[label-1]) return false;
    check_batch_recorded[label-1] = true;
    return true;
}

static void check_batch_run(int64_t base, GRef p, GRef c) {
    for (size_t i = 0; i < check_batch_count; ++i)
        g_fn145270(base, p, c, checks_to_batch[i]);
}
