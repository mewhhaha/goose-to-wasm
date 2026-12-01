/* Pair complete type and symbol rows with their already checked counterparts.
   Rows are copied from the packet before any coordinator table is changed. */
typedef struct {
    uint8_t *data;
    int64_t first, end;
    size_t width;
} BuildRows;

static bool read_build_appends(int table, int64_t first, int64_t end, size_t width, BuildRows *out) {
    if (first < 0 || end < first || !width || (uint64_t)end > SIZE_MAX / width) return false;
    const uint64_t start = (uint64_t)first * width, stop = (uint64_t)end * width;
    const uint8_t *packet = (const uint8_t *)build_packet;
    const size_t length = build_packet->size;
    size_t at = build_meta->table_offset[table];
    const size_t overhead = sizeof *build_packet + sizeof(DeltaProgram) + sizeof(DeltaChecker);
    if (length < overhead || length > DELTA_LIMIT || at < overhead ||
        at > length || length - at < sizeof(DeltaTable)) return false;
    DeltaTable info;
    memcpy(&info, packet + at, sizeof info);
    at += sizeof info;
    if (info.count != end || info.width != (int64_t)width) return false;

    uint8_t *data = malloc((size_t)(stop - start) + 1);
    SPARSE_REQUIRE(data);
    uint64_t copied = start;
    for (uint64_t i = 0; i < info.ranges; ++i) {
        DeltaRange record;
        if (length - at < sizeof record) goto reject;
        memcpy(&record, packet + at, sizeof record);
        at += sizeof record;
        if (record.offset > stop || record.size > stop - record.offset || record.size > length - at)
            goto reject;
        const uint64_t last = record.offset + record.size;
        if (last > start) {
            uint64_t lo = record.offset > start ? record.offset : start;
            if (lo != copied) goto reject;
            memcpy(data + lo - start, packet + at + lo - record.offset, (size_t)(last - lo));
            copied = last;
        }
        at += record.size;
    }
    if (copied < stop && info.shared_tail) {
        const BodyTail *file = &build_meta->tails[table];
        if (copied < file->first || stop - file->first != info.shared_tail ||
            info.shared_tail > file->capacity ||
            !delta_pread(delta_prepared_tail_fd, data + copied - start, (size_t)(stop - copied),
                         (off_t)(file->offset + copied - file->first))) goto reject;
        copied = stop;
    }
    if (copied != stop) goto reject;
    *out = (BuildRows){data, first, end, width};
    return true;
reject:
    free(data);
    return false;
}

static const uint8_t *build_append_row(const BuildRows *rows, int64_t id) {
    return id >= rows->first && id < rows->end ?
           rows->data + (size_t)(id - rows->first) * rows->width : NULL;
}

static int64_t known_build_id(int domain, int64_t id) {
    if (id < 0) return id;
    const BuildAllocationMap *map = &planned_ids[domain];
    const int64_t cut = build_meta->cut[own_table[domain]];
    if (id < cut) return build_prefix_id(domain, id);
    return map->forward && id < map->end ? map->forward[id - cut] : -1;
}

typedef struct { uint8_t offset, domain; } BuildRef;

static bool build_rebase_words(uint8_t *row, const BuildRef *refs, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        const size_t at = refs[i].offset;
        const int64_t past = cell64(row, at), canonical = known_build_id(refs[i].domain, past);
        if (past >= 0 && canonical < 0) return false;
        live_set_word(row, at, canonical);
    }
    return true;
}

static const BuildRef build_type_refs[] = {
    {8, O_TYPES}, {24, O_NODES}, {32, O_NODES}, {48, O_TOKENS},
    {112, O_TYPES}, {128, O_NODES}, {136, O_NODES},
};
static const BuildRef build_symbol_refs[] = {
    {0, O_TOKENS}, {8, O_TYPES}, {16, O_NODES}, {24, O_SCOPES}, {48, O_SYMBOLS},
    {56, O_NODES}, {80, O_SYMBOLS}, {96, O_SYMBOLS}, {104, O_NODES},
};

static bool build_type_key(uint8_t *row) {
    const int64_t kind = cell64(row, 0), pool = cell64(row, 104);
    const int64_t canonical = known_build_id(kind == 8 || kind == 9 ? O_TYPES : O_SYMBOLS, pool);
    if (pool >= 0 && canonical < 0) return false;
    live_set_word(row, 104, canonical);
    return build_rebase_words(row, build_type_refs, DELTA_COUNT(build_type_refs));
}

static bool build_symbol_key(uint8_t *row) {
    live_set_word(row, 88, -1); // The coordinator rebuilds name_next.
    return build_rebase_words(row, build_symbol_refs, DELTA_COUNT(build_symbol_refs));
}

static uint64_t build_key_hash(const uint8_t *row, size_t width) {
    if (width == 173) return live_type_hash(row);
    uint64_t h = UINT64_C(1469598103934665603);
    for (size_t i = 0; i < width; i += 8)
        h = (h ^ (uint64_t)cell64(row, i)) * UINT64_C(1099511628211);
    return h;
}

typedef struct {
    const OwnerRows prior;
    BuildAllocationMap *map;
    BuildRows worker;
    bool *used;
    TypeCandidate *index;
    size_t count, added;
} BuildInterns;

static void index_build_interns(BuildInterns *list, int domain) {
    const BuildAllocationMap *map = list->map;
    list->used = calloc((size_t)map->prior + 1, sizeof *list->used);
    list->index = malloc(((size_t)map->prior + 1) * sizeof *list->index);
    SPARSE_REQUIRE(list->used && list->index);
    for (int64_t i = 0; i < map->cut; ++i) {
        int64_t id = build_prefix_id(domain, i);
        if (id >= 0 && id < map->prior) list->used[id] = true;
    }
    for (int64_t i = map->cut; i < map->end; ++i) {
        int64_t id = map->forward[i - map->cut];
        if (id >= 0) list->used[id] = true;
    }
    const size_t width = list->worker.width;
    for (int64_t id = 0; id < map->prior; ++id) {
        if (list->used[id]) continue;
        const uint8_t *row = owner_row(list->prior, id, width);
        uint8_t key[173];
        memcpy(key, row, width);
        if (domain == O_SYMBOLS) live_set_word(key, 88, -1);
        list->index[list->count++] = (TypeCandidate){build_key_hash(key, width), id};
    }
    qsort(list->index, list->count, sizeof *list->index, compare_type_candidate);
}

static bool add_build_intern(BuildInterns *list, int64_t worker_id, int64_t id) {
    BuildAllocationMap *map = list->map;
    if (worker_id < map->cut || worker_id >= map->end || id < 0 || id >= map->prior ||
        map->forward[worker_id - map->cut] >= 0 || map->blocked[worker_id - map->cut] ||
        list->used[id]) return false;
    map->forward[worker_id - map->cut] = id;
    list->used[id] = true;
    list->added++;
    return true;
}

static size_t match_build_interns(BuildInterns *list, int domain) {
    BuildAllocationMap *map = list->map;
    const size_t width = list->worker.width;
    size_t additions = 0;
    for (int64_t i = map->cut; i < map->end; ++i) {
        if (map->forward[i - map->cut] >= 0 || map->blocked[i - map->cut]) continue;
        uint8_t key[173];
        memcpy(key, build_append_row(&list->worker, i), width);
        if (!(domain == O_TYPES ? build_type_key(key) : build_symbol_key(key))) continue;
        const uint64_t hash = build_key_hash(key, width);
        size_t first = 0, end = list->count;
        while (first < end) {
            size_t mid = first + (end - first) / 2;
            if (list->index[mid].hash < hash) first = mid + 1;
            else end = mid;
        }
        int64_t candidate = -1;
        for (; first < list->count && list->index[first].hash == hash; ++first) {
            const int64_t id = list->index[first].row;
            if (list->used[id]) continue;
            uint8_t existing[173];
            memcpy(existing, owner_row(list->prior, id, width), width);
            if (domain == O_SYMBOLS) live_set_word(existing, 88, -1);
            if (memcmp(existing, key, width)) continue;
            if (candidate >= 0) { candidate = -1; break; }
            candidate = id;
        }
        if (candidate >= 0) additions += add_build_intern(list, i, candidate);
    }
    return additions;
}

static void refine_type_symbol_rows(GRef p, GRef c) {
    BuildAllocationMap *tm = &planned_ids[O_TYPES], *sm = &planned_ids[O_SYMBOLS];
    BuildInterns types = {.prior = owner_table(p, c, T_P_types), .map = tm};
    BuildInterns symbols = {.prior = owner_table(p, c, T_P_symbols), .map = sm};
    if (!read_build_appends(T_P_types, tm->cut, tm->end, 173, &types.worker) ||
        !read_build_appends(T_P_symbols, sm->cut, sm->end, 112, &symbols.worker)) {
        free(types.worker.data);
        free(symbols.worker.data);
        fputs("LIVE_BUILD_ALLOC_INTERNS_REJECT\n", stderr);
        return;
    }
    index_build_interns(&types, O_TYPES);
    index_build_interns(&symbols, O_SYMBOLS);
    size_t changes;
    do {
        changes = match_build_interns(&types, O_TYPES);
        changes += match_build_interns(&symbols, O_SYMBOLS);
    } while (changes);
    fprintf(stderr, "LIVE_BUILD_ALLOC_INTERNS %zu %zu\n", types.added, symbols.added);
    free(types.used); free(types.index); free(types.worker.data);
    free(symbols.used); free(symbols.index); free(symbols.worker.data);
}
