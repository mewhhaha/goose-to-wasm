static void state_syntax(void) {
    int table = T_C_syntax_nodes, domain = O_SYNTAX;
    const SparseDiff *d = &native_shared->tables[table];
    if (!d->count && d->worker_len == sparse_before[table].array.len) return;
    const OwnedMap *m = &native_maps[domain];
    StateRows out = state_size(table, sizeof(LiveNode), state.final[domain]);
    live_install_node_prefix((LiveNode *)out.data, native_shared->data + d->mutations,
                            native_shared->data + d->appended, d->count, m->first);
    LiveAppends appends = live_appends(table);
    SPARSE_REQUIRE(native_shared->bytes - native_shared->syntax_tags == (size_t)(m->wlen - m->first));
    const uint8_t *tags = native_shared->data + native_shared->syntax_tags;
    for (int64_t i = m->first; i < m->wlen; i++) {
        int64_t slot = m->alias[i - m->first];
        if (slot < m->plen) continue;
        LiveNode row;
        memcpy(&row, live_append(appends, i), sizeof row);
        row = live_move_node(row, tags[i - m->first]);
        memcpy(out.data + (size_t)slot * sizeof row, &row, sizeof row);
    }
}

typedef struct {
    int64_t at;
    size_t sequence;
    int64_t target, token, frame;
} RestoredEdge;
static int state_edge_compare(const void *x, const void *y) {
    const RestoredEdge *a = x, *b = y;
    if (a->at != b->at) return cmp_i64(a->at, b->at);
    return a->sequence < b->sequence ? -1 : a->sequence > b->sequence;
}
static bool state_frame_duplicate(int64_t frame) {
    const OwnedMap *m = &native_maps[O_FRAMES];
    return frame >= m->first && live_node_id(O_FRAMES, frame) < m->plen;
}
static void state_edges(void) {
    int table = T_C_need_edges;
    LiveAppends appends = live_appends(table);
    SPARSE_REQUIRE(!native_shared->tables[table].count && appends.width == 24 &&
                   !state.before[T_C_needs].len && !sparse_before[T_C_needs].array.len &&
                   !native_shared->tables[T_C_needs].worker_len);
    int64_t prior = state.before[table].len, len = prior;
    for (int64_t i = appends.first; i < appends.len; i++) {
        if (!state_frame_duplicate(cell64(live_append(appends, i), 16))) len++;
    }
    RestoredEdge *insert = malloc((owned->sites + 1) * sizeof *insert);
    SPARSE_REQUIRE(insert != NULL);
    size_t count = 0;
    OwnerRows predecessor = state.before[T_P_nodes];
    for (size_t i = 0; i < owned->sites; i++) {
        const OwnedSite *s = &owned->site[i];
        if (state_frame_duplicate(s->frame)) continue;
        int64_t mapped = live_node_id(O_NODES, s->target);
        if (mapped < 0 || mapped >= predecessor.len ||
            !(cell64(owner_row(predecessor, mapped, 64), 8) & 256)) continue;
        SPARSE_REQUIRE(s->before <= s->after && s->after <= appends.len && s->before >= appends.first);
        bool recorded = false;
        for (int64_t j = s->before; j < s->after; j++) {
            const uint8_t *row = live_append(appends, j);
            if (cell64(row, 0) == s->target && cell64(row, 8) == s->token && cell64(row, 16) == s->frame) {
                recorded = true;
                break;
            }
        }
        if (!recorded)
            insert[count++] = (RestoredEdge){s->before, i, s->target, s->token, s->frame};
    }
    qsort(insert, count, sizeof *insert, state_edge_compare);
    StateRows out = state_size(table, 24, len + (int64_t)count);
    size_t next = 0;
    for (int64_t i = appends.first; i <= appends.len; i++) {
        while (next < count && insert[next].at <= i) {
            const RestoredEdge *s = &insert[next++];
            uint8_t *row = out.data + (size_t)prior++ * 24;
            live_set_word(row, 0, s->target);
            live_set_word(row, 8, s->token);
            live_set_word(row, 16, s->frame);
            state_relocate(table, row);
        }
        if (i == appends.len) break;
        const uint8_t *row = live_append(appends, i);
        if (!state_frame_duplicate(cell64(row, 16))) {
            uint8_t *dst = out.data + (size_t)prior++ * 24;
            memcpy(dst, row, 24);
            state_relocate(table, dst);
        }
    }
    SPARSE_REQUIRE(next == count && prior == out.len);
    state.reused_edges = count;
    free(insert);
}

static int state_u64_compare(const void *x, const void *y) {
    uint64_t a = *(const uint64_t *)x, b = *(const uint64_t *)y;
    return a < b ? -1 : a > b;
}
static void state_effect_index(DeltaChecker *c) {
    StateRows lists = state_view(T_C_effect_lists), effects = state_view(T_C_effects);
    StateRows nodes = state_view(T_P_nodes);
    SPARSE_REQUIRE(lists.len <= nodes.len);
    uint64_t *keys = malloc(((size_t)effects.len + 1) * sizeof *keys);
    SPARSE_REQUIRE(keys != NULL);
    int64_t count = 0;
    for (int64_t fn = 0; fn < lists.len; fn++) {
        const uint8_t *list = lists.data + (size_t)fn * 20;
        if (cell32(list, 16) <= 16 || (cell64(nodes.data + (size_t)fn * 64, 8) & 256)) continue;
        for (int64_t id = cell64(list, 0); id >= 0;) {
            SPARSE_REQUIRE(id < effects.len && count < effects.len);
            const uint8_t *row = effects.data + (size_t)id * 32;
            keys[count++] = ((uint64_t)fn << 34) | ((uint64_t)cell64(row, 8) << 4) |
                            (uint64_t)(cell64(row, 16) + 1);
            id = cell64(row, 24);
        }
    }
    qsort(keys, (size_t)count, sizeof *keys, state_u64_compare);
    int64_t used = 0;
    for (int64_t i = 0; i < count; i++) {
        if (!i || keys[i] != keys[i - 1]) keys[used++] = keys[i];
    }
    int64_t cap = state.before[T_C_effect_table].len;
    SPARSE_REQUIRE(cap > 0);
    while (cap <= 2 * (used + 1)) cap *= 2;
    StateRows dest = state_size(T_C_effect_table, 8, cap);
    memset(dest.data, 0, (size_t)cap * 8);
    for (int64_t i = 0; i < used; i++) {
        uint64_t key = keys[i], h = key * UINT64_C(11400714819323198485);
        size_t slot = (h ^ (h >> 31)) & (uint64_t)(cap - 1);
        while (cell64(dest.data, slot * 8)) slot = (slot + 1) & (size_t)(cap - 1);
        live_set_word(dest.data, slot * 8, (int64_t)key);
    }
    c->C_effect_table_used = used;
    free(keys);
}
