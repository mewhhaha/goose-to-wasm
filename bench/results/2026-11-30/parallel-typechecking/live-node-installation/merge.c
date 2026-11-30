/* Project the compact node records at the live ordered call. */
static const struct {
    size_t width, offset;
    int domain;
} live_fields[] = {
    {8, 0, -1},       {8, 8, -1},         {4, 16, -1},       {4, 20, O_TOKENS}, {4, 24, O_NODES},
    {4, 28, O_NODES}, {4, 32, O_NODES},   {4, 36, O_NODES},  {4, 40, O_NODES},  {4, 44, O_NODES},
    {4, 48, O_TYPES}, {4, 52, O_SYMBOLS}, {4, 56, O_SCOPES}, {4, 60, O_NODES},
};
_Static_assert(sizeof live_fields / sizeof *live_fields == LF_COUNT, "node fields");

static int64_t live_node_id(int domain, int64_t id) {
    const OwnedMap *m = &native_maps[domain];
    return id >= m->first && id < m->wlen ? m->alias[id - m->first] : id;
}

static int32_t live_symbol(int32_t id, bool node) {
    id = (int32_t)live_node_id(O_NODES, id);
    return node ? id : (int32_t)live_node_id(O_SYMBOLS, id);
}

static int32_t live_aux(int32_t id, bool type) {
    if (type)
        id = (int32_t)live_node_id(O_TYPES, id);
    return (int32_t)live_node_id(O_NODES, id);
}

static LiveNode live_move_node(LiveNode row, uint8_t tags) {
    if (tags & TAG_QUALIFIER)
        row.integer = live_node_id(O_TOKENS, row.integer);
    row.token = (int32_t)live_node_id(O_TOKENS, row.token);
    row.first = (int32_t)live_node_id(O_NODES, row.first);
    row.last = (int32_t)live_node_id(O_NODES, row.last);
    row.next = (int32_t)live_node_id(O_NODES, row.next);
    row.left = (int32_t)live_node_id(O_NODES, row.left);
    row.right = (int32_t)live_node_id(O_NODES, row.right);
    row.third = (int32_t)live_node_id(O_NODES, row.third);
    row.type = (int32_t)live_node_id(O_TYPES, row.type);
    row.symbol = live_symbol(row.symbol, tags & TAG_NODE_SYMBOL);
    row.scope = (int32_t)live_node_id(O_SCOPES, row.scope);
    row.aux = live_aux(row.aux, tags & TAG_TYPE_AUX);
    return row;
}

static void live_conflict(uint32_t row, unsigned field, int64_t prior, int64_t old,
                          int64_t worker) {
    fprintf(stderr, "LIVE_NODE_CONFLICT %" PRIu32 " %u %" PRId64 " %" PRId64 " %" PRId64 "\n", row,
            field, prior, old, worker);
    abort();
}

static void live_install_node_prefix(LiveNode *out, const uint8_t *data, const uint8_t *end,
                                     int64_t count, int64_t prefix) {
    for (int64_t i = 0; i < count; i++) {
        uint32_t pos;
        uint16_t mask;
        SPARSE_REQUIRE(end - data >= 6);
        memcpy(&pos, data, sizeof pos);
        memcpy(&mask, data + sizeof pos, sizeof mask);
        data += sizeof pos + sizeof mask;
        SPARSE_REQUIRE(pos < prefix);
        uint8_t *row = (uint8_t *)&out[pos];
        unsigned changed = mask & ((1U << LF_COUNT) - 1);
        while (changed) {
            unsigned f = (unsigned)__builtin_ctz(changed);
            changed &= changed - 1;
            size_t width = live_fields[f].width;
            uint8_t *target = row + live_fields[f].offset;
            SPARSE_REQUIRE((size_t)(end - data) >= 2 * width + (f == LF_AUX));
            if (width == 8) {
                int64_t prior = cell64(target, 0), old = cell64(data, 0), value = cell64(data, 8);
                if (f == LF_INTEGER && (mask & LF_QUALIFIER))
                    value = live_node_id(O_TOKENS, value);
                if (prior != old && prior != value)
                    live_conflict(pos, f, prior, old, value);
                memcpy(target, &value, 8);
                data += 16;
            } else {
                int32_t prior = cell32(target, 0), old = cell32(data, 0), value = cell32(data, 4);
                data += 8;
                if (f == LF_SYMBOL)
                    value = live_symbol(value, mask & LF_NODE_SYMBOL);
                else if (f == LF_AUX)
                    value = live_aux(value, *data++ != 0);
                else if (live_fields[f].domain >= 0)
                    value = (int32_t)live_node_id(live_fields[f].domain, value);
                if (prior != old && prior != value)
                    live_conflict(pos, f, prior, old, value);
                memcpy(target, &value, 4);
            }
        }
    }
    SPARSE_REQUIRE(data == end);
}

static LiveNode *live_projected;
static int64_t live_projected_len;

static void live_project_nodes(GRef p, GRef c) {
    if (!pack_live_nodes)
        return;
    SPARSE_REQUIRE(owned && compact_nodes);
    const SparseDiff *packet = &native_shared->tables[T_P_nodes];
    const OwnedMap *map = &native_maps[O_NODES];
    LiveAppends appends = live_appends(T_P_nodes);
    OwnerRows prior = owner_table(p, c, T_P_nodes);
    SPARSE_REQUIRE(prior.len == map->plen && appends.len == map->wlen &&
                   appends.first == map->first);
    SPARSE_REQUIRE(appends.width == sizeof(LiveNode) && prior.width == sizeof(LiveNode));
    uint64_t t0 = delta_ns();
    live_finish_node_maps(p, c, &live_projected_len);
    uint64_t t1 = delta_ns();
    live_projected = malloc((size_t)live_projected_len * sizeof *live_projected);
    SPARSE_REQUIRE(live_projected != NULL);
    memcpy(live_projected, prior.data, (size_t)prior.len * sizeof *live_projected);
    uint64_t t2 = delta_ns();
    live_install_node_prefix(live_projected, native_shared->data + packet->mutations,
                             native_shared->data + packet->appended, packet->count, map->first);
    uint64_t t3 = delta_ns();
    SPARSE_REQUIRE(native_shared->node_tags <= native_shared->bytes &&
                   (size_t)(map->wlen - map->first) ==
                       native_shared->bytes - native_shared->node_tags);
    const uint8_t *tags = native_shared->data + native_shared->node_tags;
    for (int64_t i = map->first; i < map->wlen; i++) {
        int64_t target = map->alias[i - map->first];
        if (target >= prior.len) {
            LiveNode row;
            memcpy(&row, live_append(appends, i), sizeof row);
            live_projected[target] = live_move_node(row, tags[i - map->first]);
        }
    }
    uint64_t t4 = delta_ns();
    fprintf(stderr,
            "LIVE_NODE_PROJECT %" PRId64 " %" PRId64 " %" PRId64 " %" PRIu64 " %" PRIu64 " %" PRIu64
            " %" PRIu64 "\n",
            live_projected_len, packet->count, live_projected_len - prior.len, t1 - t0, t2 - t1,
            t3 - t2, t4 - t3);
}

static void live_verify_nodes(GRef p, GRef c) {
    if (!live_projected)
        return;
    OwnerRows serial = owner_table(p, c, T_P_nodes);
    SPARSE_REQUIRE(serial.len == live_projected_len && serial.width == sizeof *live_projected);
    const LiveNode *reference = (const LiveNode *)serial.data;
    uint64_t t0 = delta_ns();
    if (memcmp(live_projected, reference, (size_t)serial.len * sizeof *reference) != 0) {
        int n = 0;
        for (int64_t i = 0; i < serial.len && n < 12; i++) {
            const uint8_t *a = (const uint8_t *)&live_projected[i],
                          *b = (const uint8_t *)&reference[i];
            if (!memcmp(a, b, sizeof *reference))
                continue;
            for (int f = 0; f < LF_COUNT; f++) {
                size_t pos = live_fields[f].offset;
                int64_t x = live_fields[f].width == 8 ? cell64(a, pos) : cell32(a, pos);
                int64_t y = live_fields[f].width == 8 ? cell64(b, pos) : cell32(b, pos);
                if (x != y)
                    fprintf(stderr, "LIVE_NODE_DIFFERENT %" PRId64 " %d %" PRId64 " %" PRId64 "\n",
                            i, f, x, y);
            }
            n++;
        }
        abort();
    }
    fprintf(stderr, "LIVE_NODE_VERIFIED %" PRId64 " %" PRIu64 "\n", serial.len, delta_ns() - t0);
    free(live_projected);
    live_projected = NULL;
}
