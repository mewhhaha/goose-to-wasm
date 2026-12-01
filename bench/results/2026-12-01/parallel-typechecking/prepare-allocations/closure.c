static const uint8_t *prepare_func_extra(GRef p, GRef c, bool worker, int64_t fn) {
    OwnerRows extras = owner_table(p, c, T_P_node_extras);
    if (worker && fn >= owned->base[O_NODES]) {
        LiveAppends work = live_appends(T_P_node_extras);
        for (int64_t i = work.first; i < work.len; ++i) {
            const uint8_t *row = live_append(work, i);
            if (cell32(row, 0) == fn) return row;
        }
        return NULL;
    }
    const int64_t slot = checkpoint_extra(extras, owner_table(p, c, T_P_node_extra_direct),
                                          owner_table(p, c, T_P_node_extra_slots), fn);
    return slot < 0 ? NULL : owner_row(extras, slot, 32);
}

static const uint8_t *prepare_func_row(GRef p, GRef c, bool worker, int table, int64_t id) {
    OwnerRows rows = owner_table(p, c, table);
    if (worker && id >= 0)
        return prepare_raw_row(rows, live_appends(table), id);
    return id < 0 ? NULL : owner_row(rows, id, rows.width);
}

static int64_t prepare_known_id(int domain, int64_t id) {
    return live_predecessor_id(&native_maps[domain], &id) ? id : -1;
}

static void prepare_report_function(GRef p, GRef c, bool worker, int64_t fn) {
    const uint8_t *row = prepare_func_row(p, c, worker, T_P_nodes, fn);
    int64_t symbol = cell32(row, 52), type = cell32(row, 48);
    const uint8_t *sym = prepare_func_row(p, c, worker, T_P_symbols, symbol);
    const uint8_t *extra = prepare_func_extra(p, c, worker, fn);
    const uint8_t *ty = prepare_func_row(p, c, worker, T_P_types, type);
    int64_t owner = sym ? cell64(sym, 104) : -1;
    int64_t origin = extra ? cell32(extra, 4) : -1;
    int64_t captures = extra ? cell32(extra, 8) : -1;
    int64_t result = ty ? cell64(ty, 8) : -1;
    const OwnedTape *t = &owned->side[worker ? WORKER : PREDECESSOR];
    const OwnerKey *key = find_owner_key(t->keys, t->key_count, fn);
    fprintf(stderr, "LIVE_PREP_FUNCTION %c %" PRId64 " %" PRId64 " %d %d %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %zu\n",
            worker ? 'W' : 'P', fn, worker ? prepare_known_id(O_NODES, fn) : fn,
            cell32(row, 16), cell32(row, 20), cell64(row, 8),
            owner, worker ? prepare_known_id(O_NODES, owner) : owner,
            origin, worker ? prepare_known_id(O_NODES, origin) : origin, captures, type,
            result, worker ? prepare_known_id(O_TYPES, result) : result, symbol,
            key ? (size_t)key->count : 0);
}

static void prepare_report_closure(GRef p, GRef c) {
    const char *selected = getenv("GOOSE_NATIVE_PREPARE_FUNCTION");
    if (!selected) return;
    char *end;
    int64_t fn = strtoll(selected, &end, 10);
    SPARSE_REQUIRE(end != selected && !*end && fn >= 0 && fn < native_maps[O_NODES].wlen);
    const OwnedTape *tape = &owned->side[WORKER];
    int32_t cursor = -1;
    for (int32_t i = 0; i < tape->count; ++i)
        if (tape->events[i].function == fn && tape->events[i].category == 1) {
            SPARSE_REQUIRE(cursor < 0);
            cursor = i;
        }
    SPARSE_REQUIRE(cursor >= 0);
    OwnerRows prior = owner_table(p, c, T_P_nodes);
    LiveAppends work = live_appends(T_P_nodes);
    for (int depth = 0; cursor >= 0 && depth < 8; ++depth) {
        const OwnedEvent *entry = &tape->events[cursor];
        int64_t owner = entry->function;
        prepare_report_function(p, c, true, owner);
        const uint8_t *raw = prepare_raw_row(prior, work, owner);
        int32_t token = cell32(raw, 20), kind = cell32(raw, 16);
        if (token >= 0 && token < owned->base[O_TOKENS]) {
            for (int64_t i = 0; i < prior.len; ++i) {
                const uint8_t *row = owner_row(prior, i, 64);
                if (cell32(row, 16) == kind && cell32(row, 20) == token)
                    prepare_report_function(p, c, false, i);
            }
        }
        int32_t parent = -1;
        for (int32_t i = cursor - 1; i >= 0 && parent < 0; --i)
            for (int32_t child = tape->events[i].first; child >= 0; child = tape->events[child].next)
                if (child == cursor) { parent = i; break; }
        while (parent >= 0 && tape->events[parent].function == entry->function) {
            cursor = parent;
            parent = -1;
            for (int32_t i = cursor - 1; i >= 0 && parent < 0; --i)
                for (int32_t child = tape->events[i].first; child >= 0; child = tape->events[child].next)
                    if (child == cursor) { parent = i; break; }
        }
        cursor = parent;
    }
}
