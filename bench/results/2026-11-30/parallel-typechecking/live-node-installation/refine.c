/* Extend the purely event-based maps with independently interned rows. */
typedef struct {
    const uint8_t *data;
    int64_t first, len, width;
} LiveAppends;

static LiveAppends live_appends(int table) {
    const SparseDiff *packet = &native_shared->tables[table];
    int64_t first = sparse_before[table].array.len;
    SPARSE_REQUIRE(packet->worker_len >= first && packet->appended <= native_shared->bytes);
    if (packet->worker_len > first) {
        size_t bytes = (size_t)(packet->worker_len - first) * (size_t)packet->width;
        SPARSE_REQUIRE(bytes <= native_shared->bytes - packet->appended);
    }
    return (LiveAppends){native_shared->data + packet->appended, first, packet->worker_len,
                         packet->width};
}

static const uint8_t *live_append(LiveAppends appends, int64_t slot) {
    SPARSE_REQUIRE(slot >= appends.first && slot < appends.len);
    return appends.data + (size_t)(slot - appends.first) * (size_t)appends.width;
}

static void live_set_word(void *row, size_t at, int64_t value) {
    memcpy((uint8_t *)row + at, &value, sizeof value);
}

static bool live_predecessor_id(OwnedMap *m, int64_t *value) {
    if (*value < m->first)
        return true;
    if (*value >= m->wlen || m->alias[*value - m->first] < 0)
        return false;
    *value = m->alias[*value - m->first];
    return true;
}

static bool live_alias(OwnedMap *map, bool *prior_used, int64_t local, int64_t prior) {
    SPARSE_REQUIRE(local >= map->first && local < map->wlen && prior >= map->first &&
                   prior < map->plen);
    int64_t *slot = &map->alias[local - map->first];
    if (*slot == prior)
        return false;
    SPARSE_REQUIRE(*slot < 0 && !prior_used[prior - map->first]);
    prior_used[prior - map->first] = true;
    *slot = prior;
    return true;
}

static bool *live_prior_usage(const OwnedMap *map) {
    bool *used = calloc((size_t)(map->plen - map->first) + 1, sizeof *used);
    SPARSE_REQUIRE(used != NULL);
    for (int64_t i = 0; i < map->wlen - map->first; i++) {
        int64_t slot = map->alias[i];
        if (slot >= 0)
            used[slot - map->first] = true;
    }
    return used;
}

static void live_builtin_aliases(GRef p, GRef c, bool *types_used, bool *symbols_used,
                                 size_t *type_count, size_t *symbol_count) {
    int tab = T_P_builtin_symbols;
    const SparseDiff *delta = &native_shared->tables[tab];
    const uint8_t *data = native_shared->data + delta->mutations;
    OwnerRows slots = owner_table(p, c, tab);
    OwnerRows types = owner_table(p, c, T_P_types);
    OwnerRows symbols = owner_table(p, c, T_P_symbols);
    LiveAppends local_types = live_appends(T_P_types);
    LiveAppends local_symbols = live_appends(T_P_symbols);
    OwnedMap *tm = &native_maps[O_TYPES], *sm = &native_maps[O_SYMBOLS];
    if (!delta->count)
        return;
    SPARSE_REQUIRE(delta->width == 8 && delta->worker_len == slots.len);
    SPARSE_REQUIRE((size_t)delta->count * 20 == delta->appended - delta->mutations);
    for (int64_t i = 0; i < delta->count; i++, data += 20) {
        uint32_t slot;
        memcpy(&slot, data, sizeof slot);
        int64_t a = cell64(data, 12), b = cell64(owner_row(slots, slot, 8), 0);
        if (a < sm->first || b < sm->first)
            continue;
        const uint8_t *local = live_append(local_symbols, a);
        const uint8_t *prior = owner_row(symbols, b, 112);
        SPARSE_REQUIRE(cell64(local, 72) == slot && cell64(prior, 72) == slot);
        SPARSE_REQUIRE(!memcmp(local + 16, prior + 16, 96));
        int64_t at = cell64(local, 8), bt = cell64(prior, 8);
        SPARSE_REQUIRE(!memcmp(live_append(local_types, at), owner_row(types, bt, 173), 173));
        *type_count += live_alias(tm, types_used, at, bt);
        *symbol_count += live_alias(sm, symbols_used, a, b);
    }
}

typedef struct {
    uint64_t hash;
    int64_t row;
} TypeCandidate;

static uint64_t live_type_hash(const uint8_t *row) {
    uint64_t h = UINT64_C(1469598103934665603);
    for (size_t i = 0; i < 168; i += 8)
        h = (h ^ (uint64_t)cell64(row, i)) * UINT64_C(1099511628211);
    h = (h ^ (uint32_t)cell32(row, 168)) * UINT64_C(1099511628211);
    return h ^ row[172];
}

static int compare_type_candidate(const void *a, const void *b) {
    uint64_t x = ((const TypeCandidate *)a)->hash, y = ((const TypeCandidate *)b)->hash;
    return x < y ? -1 : x > y;
}

static bool live_type_key(uint8_t *row) {
    static const struct {
        size_t offset;
        int domain;
    } refs[] = {
        {8, O_TYPES},   {24, O_NODES},  {32, O_NODES},  {48, O_TOKENS},
        {112, O_TYPES}, {128, O_NODES}, {136, O_NODES},
    };
    for (size_t i = 0; i < sizeof refs / sizeof *refs; i++) {
        int64_t id = cell64(row, refs[i].offset);
        if (!live_predecessor_id(&native_maps[refs[i].domain], &id))
            return false;
        live_set_word(row, refs[i].offset, id);
    }
    int64_t pool = cell64(row, 104), kind = cell64(row, 0);
    if (!live_predecessor_id(&native_maps[kind == 8 || kind == 9 ? O_TYPES : O_SYMBOLS], &pool))
        return false;
    live_set_word(row, 104, pool);
    return true;
}

static size_t live_interned_types(GRef p, GRef c, bool *used) {
    OwnedMap *map = &native_maps[O_TYPES];
    OwnerRows prior = owner_table(p, c, T_P_types);
    LiveAppends appends = live_appends(T_P_types);
    TypeCandidate *search = malloc(((size_t)(map->plen - map->first) + 1) * sizeof *search);
    SPARSE_REQUIRE(search != NULL && prior.len == map->plen && appends.len == map->wlen);
    size_t count = 0;
    for (int64_t i = map->first; i < map->plen; i++) {
        if (!used[i - map->first])
            search[count++] = (TypeCandidate){live_type_hash(owner_row(prior, i, 173)), i};
    }
    qsort(search, count, sizeof *search, compare_type_candidate);
    size_t total = 0, changes;
    do {
        changes = 0;
        for (int64_t i = map->first; i < map->wlen; i++) {
            if (map->alias[i - map->first] >= 0)
                continue;
            uint8_t key[173];
            memcpy(key, live_append(appends, i), sizeof key);
            if (!live_type_key(key))
                continue;
            uint64_t hash = live_type_hash(key);
            size_t lo = 0, hi = count;
            while (lo < hi) {
                size_t mid = lo + (hi - lo) / 2;
                if (search[mid].hash < hash)
                    lo = mid + 1;
                else
                    hi = mid;
            }
            int64_t candidate = -1;
            while (lo < count && search[lo].hash == hash) {
                int64_t row = search[lo++].row;
                if (memcmp(owner_row(prior, row, 173), key, sizeof key))
                    continue;
                if (candidate >= 0) {
                    candidate = -1;
                    break;
                }
                candidate = row;
            }
            if (candidate >= 0 && !used[candidate - map->first])
                changes += live_alias(map, used, i, candidate);
        }
        total += changes;
    } while (changes);
    free(search);
    return total;
}

static void live_finish_node_maps(GRef p, GRef c, int64_t *node_len) {
    bool *types_used = live_prior_usage(&native_maps[O_TYPES]);
    bool *symbols_used = live_prior_usage(&native_maps[O_SYMBOLS]);
    size_t builtin_types = 0, builtin_symbols = 0;
    live_builtin_aliases(p, c, types_used, symbols_used, &builtin_types, &builtin_symbols);
    size_t stored = live_interned_types(p, c, types_used);
    free(types_used);
    free(symbols_used);
    const int needed[] = {O_NODES, O_TOKENS, O_TYPES, O_SYMBOLS, O_SCOPES};
    for (size_t i = 0; i < sizeof needed / sizeof *needed; i++) {
        OwnedMap *m = &native_maps[needed[i]];
        int64_t next = m->plen;
        for (int64_t slot = 0; slot < m->wlen - m->first; slot++) {
            if (m->alias[slot] < 0)
                m->alias[slot] = next++;
        }
        if (needed[i] == O_NODES)
            *node_len = next;
    }
    fprintf(stderr, "LIVE_NODE_ALIASES %zu %zu %zu\n", builtin_types, builtin_symbols, stored);
}
