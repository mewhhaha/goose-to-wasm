/* Rebuild IDs and indexes that depend on publication order. */
static void state_text(void) {
    int table = T_P_text;
    const OwnedMap *m = &native_maps[O_TEXT];
    LiveAppends appends = live_appends(table);
    SPARSE_REQUIRE(!native_shared->tables[table].count && appends.width == 1);
    StateRows text = state_size(table, 1, state.final[O_TEXT]);
    for (int64_t i = m->first; i < m->wlen; i++) {
        int64_t dst = m->alias[i - m->first];
        if (dst >= m->plen) text.data[dst] = appends.data[i - m->first];
    }
    static const char *const prefixes[] = {
        "__goose_operation", "__goose_a", "__goose_b", "__goose_index",
        "__goose_result", "__goose_left_payload", "__goose_right_payload",
        "__goose_render_builder", "__goose_render_argument", "__goose_unused_parameter",
        "__goose_update_target", "__goose_update_old",
    };
    const OwnedMap *tokens = &native_maps[O_TOKENS], *nodes = &native_maps[O_NODES];
    LiveAppends local_tokens = live_appends(T_P_tokens);
    for (int64_t i = tokens->first; i < tokens->wlen; i++) {
        if (tokens->alias[i - tokens->first] < tokens->plen) continue;
        const uint8_t *t = live_append(local_tokens, i);
        int64_t start = cell32(t, 8), end = cell32(t, 12);
        if (start < m->first || end - start <= 8) continue;
        SPARSE_REQUIRE(end <= m->wlen);
        const uint8_t *bytes = appends.data + (start - m->first);
        if (memcmp(bytes, "__goose_", 8)) continue;
        for (size_t p = 0; p < sizeof prefixes / sizeof *prefixes; p++) {
            const char *prefix = prefixes[p];
            size_t len = strlen(prefix);
            if ((size_t)(end - start) <= len || memcmp(bytes, prefix, len)) continue;
            int64_t at = start + (int64_t)len, node = 0;
            for (int64_t j = end; j > at;) {
                uint8_t ch = appends.data[--j - m->first];
                if (ch < 'a' || ch > 'z' || node > INT32_MAX / 26) {
                    node = -1;
                    break;
                }
                node = node * 26 + ch - 'a';
            }
            if (node < nodes->first || node >= nodes->wlen) break;
            int64_t slot = live_node_id(O_NODES, node);
            for (int64_t j = at; j < end; j++) {
                int64_t dst = live_node_id(O_TEXT, j);
                SPARSE_REQUIRE(dst >= m->plen);
                text.data[dst] = (uint8_t)('a' + slot % 26);
                slot /= 26;
                SPARSE_REQUIRE(j + 1 == end ? slot == 0 : slot > 0);
            }
            break;
        }
    }
}

static void state_token_intern(DeltaProgram *p) {
    StateRows tokens = state_view(T_P_tokens), text = state_view(T_P_text);
    StateRows index = state_size(T_P_ident_table, 4, state.before[T_P_ident_table].len);
    SPARSE_REQUIRE(index.len > 0 && !(index.len & (index.len - 1)));
    size_t mask = (size_t)index.len - 1;
    for (int64_t i = state.before[T_P_tokens].len; i < tokens.len; i++) {
        uint8_t *t = tokens.data + (size_t)i * 32;
        if (t[30] != 1 || cell32(t, 16) <= 0) continue;
        int32_t begin = cell32(t, 8), end = cell32(t, 12);
        SPARSE_REQUIRE(begin >= 0 && end >= begin && end <= text.len);
        uint32_t h = 2166136261U;
        for (int32_t j = begin; j < end; j++) h = (h ^ text.data[j]) * 16777619U;
        live_set_word(t, 0, h);
        size_t slot = h & mask;
        for (;;) {
            int32_t cur = cell32(index.data, slot * 4);
            if (!cur) {
                SPARSE_REQUIRE((p->P_ident_count + 1) * 2 <= index.len);
                state_put32(index.data, slot * 4, i + 1);
                p->P_ident_count++;
                break;
            }
            const uint8_t *other = tokens.data + (size_t)(cur - 1) * 32;
            int32_t start = cell32(other, 8);
            if (cell64(other, 0) == h && cell32(other, 12) - start == end - begin &&
                !memcmp(text.data + begin, text.data + start, (size_t)(end - begin))) break;
            slot = (slot + 1) & mask;
        }
        state_put32(t, 16, cell32(index.data, slot * 4));
    }
}

static void state_token_columns(void) {
    int table = T_P_token_columns;
    LiveAppends work = live_appends(table);
    SPARSE_REQUIRE(!native_shared->tables[table].count);
    if (work.len == work.first) return;
    SPARSE_REQUIRE(work.width == 8);
    int64_t prior = state.before[table].len, cap = prior;
    int64_t cut = native_maps[O_TOKENS].plen;
    for (int64_t i = work.first; i < work.len; i++) {
        if (live_node_id(O_TOKENS, cell32(live_append(work, i), 0)) >= cut) cap++;
    }
    StateRows out = state_size(table, 8, cap);
    for (int64_t i = work.first; i < work.len; i++) {
        const uint8_t *src = live_append(work, i);
        int64_t token = live_node_id(O_TOKENS, cell32(src, 0));
        if (token < cut) continue;
        SPARSE_REQUIRE(!prior || token > cell32(out.data + (size_t)(prior - 1) * 8, 0));
        uint8_t *dst = out.data + (size_t)prior++ * 8;
        state_put32(dst, 0, token);
        memcpy(dst + 4, src + 4, 4);
    }
}

static void state_scope_names(uint8_t *row) {
    for (int j = 0; j < 4; j++) {
        int64_t local = cell32(row, 62 + j * 4);
        if (local < 0) continue;
        OwnerRows syms = state.before[T_P_symbols], tokens = state.before[T_P_tokens];
        const uint8_t *s = state_worker_row(T_P_symbols, local,
                                           local < syms.len ? owner_row(syms, local, 112) : NULL);
        SPARSE_REQUIRE(s != NULL);
        int64_t id = cell64(s, 0);
        const uint8_t *t = state_worker_row(T_P_tokens, id,
                                           id < tokens.len ? owner_row(tokens, id, 32) : NULL);
        SPARSE_REQUIRE(t != NULL);
        int32_t col = cell32(t, 16);
        if (t[30] != 1 || col <= 0) continue;
        int32_t hash = cell32(row, 78 + j * 4);
        const uint8_t *moved = state_row(T_P_tokens, live_node_id(O_TOKENS, id), 32);
        if (hash == (int32_t)cell64(t, 0)) state_put32(row, 78 + j * 4, (int32_t)cell64(moved, 0));
        if (hash == -col) state_put32(row, 78 + j * 4, -cell32(moved, 16));
    }
}

static void state_scope_count(void) {
    int table = T_C_scopes;
    if (!state.rows[table].data) return;
    const OwnedMap *m = &native_maps[O_SYMBOLS];
    LiveAppends symbols = live_appends(T_P_symbols);
    int64_t added = 0, projected = 0;
    for (int64_t i = symbols.first; i < symbols.len; i++) {
        if (cell64(live_append(symbols, i), 24) != 0) continue;
        added++;
        if (m->alias[i - m->first] >= m->plen) projected++;
    }
    const SparseDiff *d = &native_shared->tables[table];
    const uint8_t *change = native_shared->data + d->mutations;
    if (!d->count || cell32(change, 0)) {
        SPARSE_REQUIRE(!added);
        return;
    }
    int32_t old = cell32(change, 4 + 56), worker = cell32(change, 4 + d->width + 56);
    SPARSE_REQUIRE(worker - old == added);
    uint8_t *row = state_row(table, 0, d->width);
    state_put32(row, 56, cell32(row, 56) + projected);
}

static void state_name_index(void) {
    LiveAppends work = live_appends(T_C_linked);
    SPARSE_REQUIRE(!native_shared->tables[T_C_linked].count && work.width == 4);
    OwnerRows prior = state.before[T_C_linked];
    int64_t syms = state.final[O_SYMBOLS];
    bool *seen = calloc((size_t)syms, sizeof *seen);
    SPARSE_REQUIRE(seen != NULL);
    int64_t max = state.before[T_C_link_scopes].len - 1;
    for (int64_t i = 0; i < prior.len; i++) {
        int32_t id = cell32(prior.data, (size_t)i * 4);
        SPARSE_REQUIRE(id >= 0 && id < syms);
        seen[id] = true;
    }
    int64_t count = prior.len;
    for (int64_t i = work.first; i < work.len; i++) {
        int64_t id = live_node_id(O_SYMBOLS, cell32(live_append(work, i), 0));
        SPARSE_REQUIRE(id >= 0 && id < syms);
        if (seen[id]) continue;
        count++;
        if (id > max) max = id;
    }
    StateRows linked = state_size(T_C_linked, 4, count);
    int64_t next = prior.len;
    for (int64_t i = work.first; i < work.len; i++) {
        int64_t id = live_node_id(O_SYMBOLS, cell32(live_append(work, i), 0));
        if (seen[id]) continue;
        seen[id] = true;
        SPARSE_REQUIRE(next < count);
        state_put32(linked.data, (size_t)next++ * 4, id);
    }
    free(seen);
    SPARSE_REQUIRE(next == count);
    int64_t cap = state.before[T_C_name_table].len;
    SPARSE_REQUIRE(cap > 0);
    while (cap <= count) cap *= 2;
    StateRows index = state_size(T_C_name_table, 4, cap);
    StateRows scopes = state_size(T_C_link_scopes, 4, max + 1);
    StateRows hashes = state_size(T_C_name_hashes, 4, max + 1);
    memset(index.data, 0xff, (size_t)cap * 4);
    memset(scopes.data, 0xff, (size_t)scopes.len * 4);
    memset(hashes.data, 0, (size_t)hashes.len * 4);
    for (int64_t i = 0; i < count; i++) {
        int64_t id = cell32(linked.data, (size_t)i * 4);
        uint8_t *s = state_row(T_P_symbols, id, 112);
        const uint8_t *t = state_row(T_P_tokens, cell64(s, 0), 32);
        int64_t scope = cell64(s, 24);
        int32_t name = -cell32(t, 16);
        SPARSE_REQUIRE(t[30] == 1 && name < 0);
        uint64_t h = (uint64_t)name * UINT64_C(11400714819323198485) ^
                     (uint64_t)scope * UINT64_C(14029467366897019727);
        size_t slot = ((h ^ (h >> 31)) & (uint64_t)(cap - 1)) * 4;
        live_set_word(s, 88, cell32(index.data, slot));
        state_put32(index.data, slot, id);
        state_put32(scopes.data, (size_t)id * 4, scope);
        state_put32(hashes.data, (size_t)id * 4, name);
    }
}

static void state_type_index(DeltaProgram *p) {
    const StateRows types = state_view(T_P_types);
    int64_t cap = state.before[T_P_type_buckets].len;
    SPARSE_REQUIRE(cap > 0);
    while (types.len > cap) cap *= 2;
    StateRows index = state_size(T_P_type_buckets, 16, cap);
    StateRows links = state_size(T_P_type_links, 16, types.len);
    memset(index.data, 0xff, (size_t)cap * 16);
    for (int64_t i = 0; i < types.len; i++) {
        const uint8_t *row = types.data + (size_t)i * 173;
        int64_t kind = cell64(row, 0);
        int64_t keys[] = {kind, cell64(row, 8), cell64(row, 16), cell64(row, 40),
                          kind == 5 ? -1 : cell64(row, 24)};
        uint64_t h = UINT64_C(1469598103934665603);
        for (size_t k = 0; k < sizeof keys / sizeof *keys; k++) {
            h = (h ^ (uint64_t)keys[k]) * UINT64_C(1099511628211);
            h ^= h >> 29;
        }
        h >>= 1;
        uint8_t *bucket = index.data + (h & (uint64_t)(cap - 1)) * 16;
        int64_t tail = cell64(bucket, 8);
        if (tail < 0) live_set_word(bucket, 0, i);
        else live_set_word(links.data + (size_t)tail * 16, 0, i);
        live_set_word(bucket, 8, i);
        live_set_word(links.data + (size_t)i * 16, 0, -1);
        live_set_word(links.data + (size_t)i * 16, 8, (int64_t)h);
    }
    p->P_type_indexed = types.len;
}

static void state_spec_index(void) {
    StateRows specs = state_view(T_C_specializations);
    int64_t cap = state.before[T_C_spec_hash_table].len, len = state.before[T_C_specialization_rows].len;
    SPARSE_REQUIRE(cap > 0);
    while (cap <= 2 * specs.len) cap *= 2;
    for (int64_t i = 0; i < specs.len; i++) {
        int64_t id = cell64(specs.data + (size_t)i * 56, 0);
        if (id >= len) len = id + 1;
    }
    StateRows hash = state_size(T_C_spec_hash_table, 4, cap);
    StateRows owners = state_size(T_C_specialization_rows, 16, len);
    memset(hash.data, 0xff, (size_t)cap * 4);
    memset(owners.data, 0xff, (size_t)len * 16);
    for (int64_t i = 0; i < specs.len; i++) {
        uint8_t *row = specs.data + (size_t)i * 56;
        int64_t owner = cell64(row, 0);
        SPARSE_REQUIRE(owner >= 0 && owner < len);
        uint8_t *o = owners.data + (size_t)owner * 16;
        size_t slot = ((uint64_t)cell64(row, 32) & (uint64_t)(cap - 1)) * 4;
        live_set_word(row, 48, cell32(hash.data, slot));
        state_put32(hash.data, slot, i);
        int64_t tail = cell64(o, 8);
        live_set_word(row, 40, -1);
        if (tail < 0) live_set_word(o, 0, i);
        else live_set_word(specs.data + (size_t)tail * 56, 40, i);
        live_set_word(o, 8, i);
    }
}

static void state_extra_index(DeltaProgram *p) {
    StateRows extras = state_view(T_P_node_extras);
    int64_t direct = state.before[T_P_node_extra_direct].len;
    int64_t cap = state.before[T_P_node_extra_slots].len;
    int64_t neg = 0;
    for (int64_t i = 0; i < extras.len; i++) {
        int64_t key = cell32(extras.data + (size_t)i * 32, 0);
        if (key >= direct) direct = key + 1;
        if (key < 0) neg++;
    }
    SPARSE_REQUIRE(cap > 0);
    while (cap <= (neg - 1) * 2) cap *= 2;
    StateRows dest = state_size(T_P_node_extra_direct, 4, direct);
    StateRows hashed = state_size(T_P_node_extra_slots, 4, cap);
    memset(dest.data, 0, (size_t)direct * 4);
    memset(hashed.data, 0, (size_t)cap * 4);
    for (int64_t i = 0; i < extras.len; i++) {
        int64_t key = cell32(extras.data + (size_t)i * 32, 0);
        if (key >= 0) {
            SPARSE_REQUIRE(!cell32(dest.data, (size_t)key * 4));
            state_put32(dest.data, (size_t)key * 4, i + 1);
            continue;
        }
        uint64_t h = (uint64_t)key * UINT64_C(11400714819323198485);
        size_t slot = (h ^ (h >> 32)) & (uint64_t)(cap - 1);
        while (cell32(hashed.data, slot * 4)) slot = (slot + 1) & (size_t)(cap - 1);
        state_put32(hashed.data, slot * 4, i + 1);
    }
    p->P_node_extra_neg = neg;
}
