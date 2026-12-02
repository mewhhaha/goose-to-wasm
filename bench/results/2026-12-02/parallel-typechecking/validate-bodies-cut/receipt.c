/* Publish the checked signature, effect list and return roots of an
 * inherited frame without rechecking its partially typed body. */
enum { FRONTIER_LIST_LIMIT = 1024, FRONTIER_LISTS = 2, FRONTIER_LATE_LIMIT = 16 };
typedef struct {
    int heads, rows, domain;
    size_t width, root_at;
} FrontierLayout;

static const FrontierLayout frontier_layouts[FRONTIER_LISTS] = {
    {T_C_effect_lists, T_C_effects, O_EFFECTS, 32, 8},
    {T_C_return_root_lists, T_C_return_roots, O_RETURNS, 40, 16},
};

typedef struct {
    int64_t id;
    uint8_t bytes[40];
} FrontierRow;

typedef struct {
    int64_t ordered, local;
    int64_t name, type, node, slot, flags, owner;
} FrontierSymbol;

typedef struct {
    FrontierRow rows[FRONTIER_LIST_LIMIT];
    FrontierSymbol late[FRONTIER_LATE_LIMIT];
    size_t count, late_count, copied_offset, copied_count;
    int64_t copied;
    int32_t head_count;
} FrontierList;

typedef struct {
    sem_t ready;
    bool sealed, valid;
    int64_t type, result, flags;
    int32_t token, symbol;
    FrontierList lists[FRONTIER_LISTS];
} FrontierReceipt;

static FrontierReceipt *frontier_receipts;
static bool frontier_resolve_late;

static int frontier_index(int64_t fn) {
    for (size_t i = 0; i < FRONTIER_COUNT; ++i)
        if (fn == frontier_functions[i]) return (int)i;
    return -1;
}

static int64_t frontier_list_head(OwnerRows lists, int64_t fn) {
    return fn < lists.len ? cell64(owner_row(lists, fn, 20), 0) : -1;
}

static bool frontier_scope_safe(GRef p, GRef c, int64_t fn) {
    OwnerRows environments = owner_table(p, c, T_C_environment_heads);
    return fn >= environments.len || cell64(owner_row(environments, fn, 8), 0) < 0;
}

static FrontierSymbol frontier_symbol(const uint8_t *row, int64_t id) {
    return (FrontierSymbol){id, -1, cell64(row, 0), cell64(row, 8), cell64(row, 16),
                            cell64(row, 32), cell64(row, 40), cell64(row, 56)};
}

static bool frontier_match_symbol(const FrontierSymbol *key, const uint8_t *row) {
    return key->name == cell64(row, 0) && key->type == cell64(row, 8) &&
           key->node == cell64(row, 16) && key->slot == cell64(row, 32) &&
           key->flags == cell64(row, 40) && key->owner == cell64(row, 56);
}

static bool frontier_symbol_inherited(const FrontierSymbol *key) {
    return key->name >= 0 && key->name < owned->base[O_TOKENS] &&
           key->type >= 0 && key->type < owned->base[O_TYPES] &&
           key->node >= 0 && key->node < owned->base[O_NODES] &&
           key->owner >= 0 && key->owner < owned->base[O_NODES];
}

static bool frontier_pack_list(FrontierList *out, const FrontierLayout *layout,
                               GRef p, GRef c, int64_t fn) {
    const OwnerRows heads = owner_table(p, c, layout->heads);
    const OwnerRows rows = owner_table(p, c, layout->rows);
    const OwnerRows symbols = owner_table(p, c, T_P_symbols);
    size_t late_rows = 0;
    bool valid = true;
    if (fn < heads.len) out->head_count = cell32(owner_row(heads, fn, 20), 16);
    for (int64_t at = frontier_list_head(heads, fn); at >= 0;) {
        if (out->count == FRONTIER_LIST_LIMIT) return false;
        const uint8_t *row = owner_row(rows, at, layout->width);
        const int64_t root = cell64(row, layout->root_at);
        if (cell64(row, 0) != fn || (layout->domain == O_EFFECTS && root < 0)) return false;
        if (root >= owned->base[O_SYMBOLS]) {
            late_rows++;
            size_t i = 0;
            while (i < out->late_count && out->late[i].ordered != root) ++i;
            if (i == out->late_count) {
                if (i == FRONTIER_LATE_LIMIT) return false;
                const uint8_t *s = owner_row(symbols, root, 112);
                FrontierSymbol key = frontier_symbol(s, root);
                out->late[out->late_count++] = key;
                valid &= frontier_resolve_late && frontier_symbol_inherited(&key);
                fprintf(stderr, "LIVE_FRONTIER_LATE_SYMBOL %" PRId64 " %d %" PRId64
                        " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                        " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                        fn, layout->domain, at, root, cell64(s, 0), cell64(s, 8),
                        cell64(s, 16), cell64(s, 24), cell64(s, 32), cell64(s, 40), cell64(s, 56));
            }
        }
        FrontierRow *entry = &out->rows[out->count++];
        entry->id = at;
        memcpy(entry->bytes, row, layout->width);
        at = cell64(row, layout->width - 8);
    }
    if (out->late_count)
        fprintf(stderr, "LIVE_FRONTIER_LATE_ROOTS %" PRId64 " %d %zu %zu %" PRId64 "\n",
                fn, layout->domain, late_rows, out->late_count, owned->base[O_SYMBOLS]);
    return valid;
}

static bool frontier_ready_summary(FrontierReceipt *out, GRef p, GRef c, int64_t fn) {
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const OwnerRows types = owner_table(p, c, T_P_types);
    const uint8_t *node = owner_row(nodes, fn, 64);
    out->flags = cell64(node, 8);
    out->type = cell32(node, 48);
    out->token = cell32(node, 20);
    out->symbol = cell32(node, 52);
    if (!(out->flags & 256) || out->type < 0 || out->type >= owned->base[O_TYPES] ||
        !frontier_scope_safe(p, c, fn)) return false;
    out->result = cell64(owner_row(types, out->type, 173), 8);
    if (out->result < 0 || out->result >= owned->base[O_TYPES]) return false;
    for (size_t i = 0; i < FRONTIER_LISTS; ++i)
        if (!frontier_pack_list(&out->lists[i], &frontier_layouts[i], p, c, fn)) return false;
    return true;
}

static void frontier_receipts_begin(void) {
    frontier_resolve_late = getenv("GOOSE_EARLY_FRONTIER_RESOLVE") != NULL;
    frontier_receipts = stream_mapping(FRONTIER_COUNT * sizeof *frontier_receipts);
    for (size_t i = 0; i < FRONTIER_COUNT; ++i)
        SPARSE_REQUIRE(sem_init(&frontier_receipts[i].ready, 1, 0) == 0);
}

static bool frontier_local_symbols(FrontierList *list, GRef p, GRef c, int64_t fn) {
    const OwnerRows symbols = owner_table(p, c, T_P_symbols);
    for (size_t i = 0; i < list->late_count; ++i) {
        FrontierSymbol *key = &list->late[i];
        int64_t match = -1;
        for (int64_t id = owned->base[O_SYMBOLS]; id < symbols.len; ++id) {
            if (!frontier_match_symbol(key, owner_row(symbols, id, 112))) continue;
            if (match >= 0) return false;
            match = id;
        }
        fprintf(stderr, "LIVE_FRONTIER_RESOLVE %" PRId64 " %" PRId64 " %" PRId64
                " %" PRId64 "\n", fn, key->ordered, match, symbols.len);
        if (match < 0) return false;
        key->local = match;
    }
    return true;
}

static int64_t frontier_local_root(const FrontierList *list, int64_t root) {
    for (size_t i = 0; i < list->late_count; ++i)
        if (list->late[i].ordered == root) return list->late[i].local;
    return root;
}

static void frontier_publish(GRef p, GRef c, int64_t fn) {
    const int index = frontier_index(fn);
    if (!frontier_receipts || index < 0) return;
    FrontierReceipt *record = &frontier_receipts[index];
    if (record->sealed) return;
    if (!(cell64(owner_row(owner_table(p, c, T_P_nodes), fn, 64), 8) & 256)) return;
    record->valid = frontier_ready_summary(record, p, c, fn);
    record->sealed = true;
    SPARSE_REQUIRE(sem_post(&record->ready) == 0);
    fprintf(stderr, "LIVE_FRONTIER_READY %" PRId64 " %d %zu %zu\n",
            fn, record->valid, record->lists[0].count, record->lists[1].count);
}

typedef struct {
    int64_t first, last;
    size_t count;
} FrontierPrefix;

static bool frontier_list_prefix(const FrontierList *list, const FrontierLayout *layout,
                                 FrontierPrefix *prefix, GRef p, GRef c, int64_t fn) {
    const OwnerRows heads = owner_table(p, c, layout->heads);
    const OwnerRows rows = owner_table(p, c, layout->rows);
    *prefix = (FrontierPrefix){.first = frontier_list_head(heads, fn), .last = -1};
    for (int64_t at = prefix->first; at >= 0;) {
        if (prefix->count >= list->count) return false;
        const FrontierRow *expected = &list->rows[prefix->count++];
        const uint8_t *local = owner_row(rows, at, layout->width);
        if (at != expected->id || memcmp(local, expected->bytes, layout->width - 8)) return false;
        prefix->last = at;
        at = cell64(local, layout->width - 8);
    }
    return true;
}

static void frontier_install_list(FrontierList *list, const FrontierLayout *layout,
                                  FrontierPrefix prefix, GRef p, GRef c, int64_t fn) {
    const size_t added = list->count - prefix.count;
    if (!added) return;
    OwnerRows heads = owner_table(p, c, layout->heads), rows = owner_table(p, c, layout->rows);
    if (fn >= heads.len) {
        GRef index = delta_ref(g_address(p), g_address(c), layout->heads);
        const int64_t first = heads.len;
        g_reserve(index, 3, -1, 0, 20, fn + 1);
        g_set_len(index, 3, -1, 0, fn + 1);
        heads = owner_table(p, c, layout->heads);
        for (int64_t i = first; i <= fn; ++i) {
            uint8_t *row = (uint8_t *)owner_row(heads, i, 20);
            live_set_word(row, 0, -1);
            live_set_word(row, 8, -1);
            state_put32(row, 16, 0);
        }
    }

    list->copied = rows.len;
    list->copied_offset = prefix.count;
    list->copied_count = added;
    const int64_t end = rows.len + (int64_t)added;
    const size_t next_at = layout->width - 8;
    GRef array = delta_ref(g_address(p), g_address(c), layout->rows);
    g_reserve(array, 3, -1, 0, layout->width, end);
    g_set_len(array, 3, -1, 0, end);
    rows = owner_table(p, c, layout->rows);
    for (size_t i = 0; i < added; ++i) {
        const int64_t id = list->copied + (int64_t)i;
        uint8_t *row = (uint8_t *)owner_row(rows, id, layout->width);
        memcpy(row, list->rows[prefix.count+i].bytes, next_at);
        live_set_word(row, layout->root_at,
                      frontier_local_root(list, cell64(row, layout->root_at)));
        live_set_word(row, next_at, i+1 == added ? -1 : id+1);
    }
    if (prefix.last >= 0)
        live_set_word((uint8_t *)owner_row(rows, prefix.last, layout->width), next_at, list->copied);
    uint8_t *head = (uint8_t *)owner_row(heads, fn, 20);
    live_set_word(head, 0, prefix.first < 0 ? list->copied : prefix.first);
    live_set_word(head, 8, end-1);
    state_put32(head, 16, list->head_count);
}

static int frontier_import(GRef p, GRef c, int64_t fn) {
    if (!frontier_receipts || !delta_child || stream_stage != 1) return false;
    const int index = frontier_index(fn);
    if (index < 0) return false;
    FrontierReceipt *record = &frontier_receipts[index];
    const uint64_t start = delta_ns();
    struct timespec deadline;
    SPARSE_REQUIRE(clock_gettime(CLOCK_REALTIME, &deadline) == 0);
    deadline.tv_sec++;
    int status;
    do { status = sem_timedwait(&record->ready, &deadline); } while (status < 0 && errno == EINTR);
    if (status || !record->valid) {
        fprintf(stderr, "LIVE_FRONTIER_DECLINED %" PRId64 " %d\n", fn, status);
        return false;
    }
    OwnerRows nodes = owner_table(p, c, T_P_nodes), types = owner_table(p, c, T_P_types);
    uint8_t *node = (uint8_t *)owner_row(nodes, fn, 64);
    const int64_t permitted = 256 | 8192 | INT64_C(68719476736) | INT64_C(137438953472);
    if (cell32(node, 20) != record->token || cell32(node, 52) != record->symbol ||
        cell32(node, 48) != record->type ||
        cell64(owner_row(types, record->type, 173), 8) != record->result ||
        ((cell64(node, 8) ^ record->flags) & ~permitted) || !frontier_scope_safe(p, c, fn)) {
        fprintf(stderr, "LIVE_FRONTIER_SIGNATURE %" PRId64 "\n", fn);
        return false;
    }

    FrontierPrefix prefixes[FRONTIER_LISTS];
    for (size_t i = 0; i < FRONTIER_LISTS; ++i) {
        if (!frontier_local_symbols(&record->lists[i], p, c, fn)) return false;
        if (frontier_list_prefix(&record->lists[i], &frontier_layouts[i], &prefixes[i], p, c, fn)) continue;
        fprintf(stderr, "LIVE_FRONTIER_PREFIX %" PRId64 " %zu\n", fn, i);
        return false;
    }
    for (size_t i = 0; i < FRONTIER_LISTS; ++i)
        frontier_install_list(&record->lists[i], &frontier_layouts[i], prefixes[i], p, c, fn);
    live_set_word(node, 8, record->flags);
    fprintf(stderr, "LIVE_FRONTIER_IMPORT %" PRId64 " %zu %zu %" PRIu64 "\n",
            fn, record->lists[0].copied_count, record->lists[1].copied_count, delta_ns() - start);
    return true;
}

static bool frontier_alias(void) {
    if (!frontier_receipts || stream_stage != 1) return true;
    for (size_t kind = 0; kind < FRONTIER_LISTS; ++kind) {
        const FrontierLayout *layout = &frontier_layouts[kind];
        OwnedMap *map = &native_maps[layout->domain];
        const OwnerRows prior = state.before[layout->rows];
        const LiveAppends work = live_appends(layout->rows);
        const size_t next_at = layout->width - 8;
        for (size_t n = 0; n < FRONTIER_COUNT; ++n) {
            const FrontierList *list = &frontier_receipts[n].lists[kind];
            for (size_t i = 0; i < list->copied_count; ++i) {
                const FrontierRow *expected = &list->rows[list->copied_offset+i];
                const int64_t local = list->copied + (int64_t)i;
                if (local < map->first || local >= map->wlen || expected->id < 0 || expected->id >= map->plen)
                    return false;
                const uint8_t *w = live_append(work, local);
                const uint8_t *p = owner_row(prior, expected->id, layout->width);
                int64_t existing = map->alias[local - map->first];
                const size_t root_at = layout->root_at, after_root = root_at + 8;
                const int64_t root = cell64(p, root_at), local_root = cell64(w, root_at);
                const uint8_t *ordered_symbol = root < owned->base[O_SYMBOLS] ? NULL :
                    owner_row(state.before[T_P_symbols], root, 112);
                if (memcmp(w, p, root_at) || memcmp(w+after_root, p+after_root, next_at-after_root) ||
                    local_root != frontier_local_root(list, root) ||
                    (ordered_symbol && live_node_id(O_SYMBOLS, local_root) != root) ||
                    memcmp(p, expected->bytes, layout->width) ||
                    cell64(w, next_at) != (i+1 == list->copied_count ? -1 : local+1) ||
                    (existing >= 0 && existing != expected->id)) return false;
                map->alias[local-map->first] = expected->id;
            }
            if (list->copied_count)
                fprintf(stderr, "LIVE_FRONTIER_ALIAS %" PRId64 " %zu %zu\n",
                        frontier_functions[n], kind, list->copied_count);
        }
    }
    return true;
}
