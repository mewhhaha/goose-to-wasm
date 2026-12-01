static bool prepare_origin_trace(void) {
    return stream_stage == 1 && stream_target == 1028544 &&
           getenv("GOOSE_NATIVE_PREPARE_ORIGINS");
}

static void prepare_trace_events(const OwnedTape *t, char role) {
    int32_t *parent = malloc(((size_t)t->count + 1) * sizeof *parent);
    SPARSE_REQUIRE(parent);
    for (int32_t i = 0; i < t->count; ++i) parent[i] = -1;
    for (int32_t i = 0; i < t->count; ++i)
        for (int32_t child = t->events[i].first; child >= 0; child = t->events[child].next)
            parent[child] = i;
    for (int32_t i = 0; i < t->count; ++i) {
        const OwnedEvent *e = &t->events[i];
        fprintf(stderr, "LIVE_PREP_EVENT %c %d %d %" PRId64 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                role, i, parent[i], e->category, e->function,
                e->begin[O_NODES], e->end[O_NODES], e->begin[O_TYPES], e->end[O_TYPES],
                e->begin[O_TOKENS], e->end[O_TOKENS], e->begin[O_SPECS], e->end[O_SPECS]);
    }
    free(parent);
}

static const uint8_t *prepare_raw_row(OwnerRows prior, LiveAppends work, int64_t id) {
    if (id < 0) return NULL;
    return id < work.first ? owner_row(prior, id, work.width) : live_append(work, id);
}

static void prepare_report_type(const uint8_t *row, const char *role,
                                int64_t fn, int position, int64_t id) {
    if (!row) return;
    fprintf(stderr, "LIVE_PREP_TYPE %s %" PRId64 " %d %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 "\n",
            role, fn, position, id, cell64(row, 0), cell64(row, 8), cell64(row, 24),
            cell64(row, 40), cell64(row, 48), cell64(row, 136),
            cell64(row, 104), cell64(row, 112));
}

static void prepare_report_operations(GRef p, GRef c, bool worker) {
    OwnerRows nodes = owner_table(p, c, T_P_nodes), types = owner_table(p, c, T_P_types);
    OwnerRows ops = owner_table(p, c, T_C_operation_functions);
    LiveAppends n = {NULL, nodes.len, nodes.len, 64};
    LiveAppends t = {NULL, types.len, types.len, 173};
    LiveAppends o = {NULL, ops.len, ops.len, 8};
    if (worker) {
        n = live_appends(T_P_nodes);
        t = live_appends(T_P_types);
        o = live_appends(T_C_operation_functions);
    }
    const char *role = worker ? "W" : "P";
    for (int64_t i = owned->base[O_OPERATIONS]; i < o.len; ++i) {
        int64_t fn = cell64(prepare_raw_row(ops, o, i), 0);
        const uint8_t *row = prepare_raw_row(nodes, n, fn);
        int64_t current = fn;
        bool mapped = !worker || live_predecessor_id(&native_maps[O_NODES], &current);
        const OwnedTape *tape = &owned->side[worker ? WORKER : PREDECESSOR];
        const OwnerKey *key = find_owner_key(tape->keys, tape->key_count, fn);
        fprintf(stderr, "LIVE_PREP_OPERATION %s %" PRId64 " %" PRId64 " %" PRId64
                " %d %d %d %d %zu\n", role, i, fn, mapped ? current : -1,
                cell32(row, 20), cell32(row, 60), cell32(row, 48), cell32(row, 52),
                key ? (size_t)key->count : 0);
        int64_t formal = cell32(row, 24);
        for (int operand = 0; operand < 2 && formal >= 0; ++operand) {
            const uint8_t *param = prepare_raw_row(nodes, n, formal);
            int32_t type = cell32(param, 48);
            prepare_report_type(prepare_raw_row(types, t, type), role, fn, operand, type);
            int64_t ordered = type;
            if (worker && live_predecessor_id(&native_maps[O_TYPES], &ordered))
                fprintf(stderr, "LIVE_PREP_OPERAND_MAP %" PRId64 " %d %d %" PRId64 "\n",
                        fn, operand, type, ordered);
            formal = cell32(param, 32);
        }
    }
}

static void prepare_trace_prefix(GRef p, GRef c) {
    prepare_trace_events(&owned->side[WORKER], 'W');
    prepare_trace_events(&owned->side[PREDECESSOR], 'P');
    prepare_report_operations(p, c, true);
    prepare_report_operations(p, c, false);
}

static void begin_prepare_ordered_trace(void) {
    if (prepare_origin_trace()) {
        prepare_ordered_tape = calloc(1, sizeof *prepare_ordered_tape);
        SPARSE_REQUIRE(prepare_ordered_tape);
    }
}

static void finish_prepare_ordered_trace(GRef p, GRef c) {
    if (!prepare_ordered_tape) return;
    const OwnedTape *tape = prepare_ordered_tape;
    SPARSE_REQUIRE(tape->depth == 0);
    prepare_trace_events(tape, 'S');
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const int64_t prior = state.before[T_P_nodes].len;
    const int64_t end = prior + 500 > nodes.len ? nodes.len : prior + 500;
    for (int64_t id = prior; id < end; ++id) {
        const uint8_t *row = owner_row(nodes, id, 64);
        fprintf(stderr, "LIVE_PREP_ORDERED_NODE %" PRId64 " %d %d %d %d\n",
                id, cell32(row, 16), cell32(row, 20), cell32(row, 48), cell32(row, 52));
    }
    free(prepare_ordered_tape);
    prepare_ordered_tape = NULL;
}
