#define CHECK_TRACE_CAPACITY 32768

typedef struct {
    uint64_t start, finish;
    int64_t fn, parent, token, active;
    int64_t specs, types, effects, nodes, symbols;
    int64_t add_specs, add_types, add_effects, add_nodes, add_symbols;
    int64_t diagnostics, warnings;
} CheckTraceEvent;

static CheckTraceEvent check_trace_events[CHECK_TRACE_CAPACITY];
static size_t check_trace_count;
static int64_t check_trace_parent = -1;
static bool check_trace_enabled, check_trace_configured;

static void check_trace_report(void) {
    for (size_t i = 0; i < check_trace_count; ++i) {
        const CheckTraceEvent *e = &check_trace_events[i];
        fprintf(stderr, "LIVE_CHECK_BATCH_BODY %zu %" PRId64 " %" PRId64 " %" PRId64
            " %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            i, e->parent, e->fn, e->token, e->start, e->finish, e->active,
            e->specs, e->types, e->effects, e->nodes, e->symbols,
            e->add_specs, e->add_types, e->add_effects, e->add_nodes,
            e->add_symbols, e->diagnostics, e->warnings);
    }
    check_trace_count = 0;
}

static bool profile_engine_tree(int64_t base, GRef p, GRef c, int64_t fn) {
    if (!check_trace_configured) {
        check_trace_configured = true;
        check_trace_enabled = getenv("GOOSE_PROFILE_CHECK_BATCHES") != NULL;
        if (check_trace_enabled) SPARSE_REQUIRE(atexit(check_trace_report) == 0);
    }
    if (!check_trace_enabled || fn < 0) return false;
    const g_t17 syntax = look_node((DeltaProgram *)g_address(p), fn);
    if ((syntax.f1 & 256) || syntax.f8 < 0) return false;
    size_t index = check_trace_count++;
    SPARSE_REQUIRE(index < CHECK_TRACE_CAPACITY);
    CheckTraceEvent *e = &check_trace_events[index];
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    *e = (CheckTraceEvent){
        .fn = fn, .token = syntax.f3, .parent = check_trace_parent,
        .active = checker->C_function_node,
        .specs = resume_spec_count(p, c), .types = owner_table(p, c, T_P_types).len,
        .effects = owner_table(p, c, T_C_effects).len,
        .nodes = owner_table(p, c, T_P_nodes).len, .symbols = owner_table(p, c, T_P_symbols).len,
        .diagnostics = owner_table(p, c, T_P_diagnostics).len,
        .warnings = owner_table(p, c, T_P_warnings).len,
    };
    check_trace_parent = (int64_t)index;
    e->start = delta_ns();
    profile_engine_check(base, p, c, fn);
    e->finish = delta_ns();
    check_trace_parent = e->parent;
    e->add_specs = resume_spec_count(p, c) - e->specs;
    e->add_types = owner_table(p, c, T_P_types).len - e->types;
    e->add_effects = owner_table(p, c, T_C_effects).len - e->effects;
    e->add_nodes = owner_table(p, c, T_P_nodes).len - e->nodes;
    e->add_symbols = owner_table(p, c, T_P_symbols).len - e->symbols;
    e->diagnostics = owner_table(p, c, T_P_diagnostics).len - e->diagnostics;
    e->warnings = owner_table(p, c, T_P_warnings).len - e->warnings;
    return true;
}
