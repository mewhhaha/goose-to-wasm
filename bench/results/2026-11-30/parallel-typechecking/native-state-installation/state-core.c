/* Trial and in-place storage for the ordered packet installation. */
typedef struct {
    uint8_t *data;
    int64_t len, width;
} StateRows;

static struct {
    GRef p, c;
    OwnerRows before[DELTA_TABLES];
    StateRows rows[DELTA_TABLES];
    int64_t final[O_COUNT];
    size_t reused_edges;
} state;


static StateRows state_view(int table) {
    if (state.rows[table].data) return state.rows[table];
    OwnerRows before = state.before[table];
    return (StateRows){(uint8_t *)before.data, before.len, before.width};
}

static uint8_t *state_row(int table, int64_t index, int64_t width) {
    StateRows a = state_view(table);
    SPARSE_REQUIRE(index >= 0 && index < a.len && a.width == width);
    return a.data + (size_t)index * (size_t)width;
}

static StateRows state_size(int table, int64_t width, int64_t len) {
    SPARSE_REQUIRE(!state.rows[table].data && width > 0 && len >= 0);
    OwnerRows before = state.before[table];
    SPARSE_REQUIRE(!before.len || before.width == width);
    uint8_t *data;
    if (install_mode == 2) {
        GRef ref = delta_ref(g_address(state.p), g_address(state.c), table);
        if (len > before.len) g_reserve(ref, 3, -1, 0, width, len);
        g_set_len(ref, 3, -1, 0, len);
        data = (uint8_t *)owner_table(state.p, state.c, table).data;
    } else {
        size_t saved = (size_t)(before.len < len ? before.len : len) * (size_t)width;
        data = malloc((size_t)len * (size_t)width + 1);
        SPARSE_REQUIRE(data != NULL);
        if (saved) memcpy(data, before.data, saved);
    }
    return state.rows[table] = (StateRows){data, len, width};
}

static void state_put32(void *row, size_t at, int64_t value) {
    int32_t narrowed = (int32_t)value;
    SPARSE_REQUIRE(narrowed == value);
    memcpy((uint8_t *)row + at, &narrowed, sizeof narrowed);
}

/* Rows in the worker's ordinary, full-row packet are sorted by prefix index. */
static const uint8_t *state_worker_row(int table, int64_t index, const uint8_t *unchanged) {
    const SparseDiff *d = &native_shared->tables[table];
    int64_t first = sparse_before[table].array.len;
    if (index < 0 || index >= d->worker_len) return NULL;
    if (index >= first) return live_append(live_appends(table), index);
    SPARSE_REQUIRE(!sparse_compact_node(table));
    const uint8_t *head = native_shared->data + d->mutations;
    size_t record = 4 + (size_t)d->width * 2;
    size_t lo = 0, hi = (size_t)d->count;
    while (lo < hi) {
        size_t mid = lo + (hi - lo) / 2;
        uint32_t slot = (uint32_t)cell32(head + mid * record, 0);
        if (slot < index) lo = mid + 1;
        else hi = mid;
    }
    if (lo < (size_t)d->count && (uint32_t)cell32(head + lo * record, 0) == index)
        return head + lo * record + 4 + d->width;
    return unchanged;
}

static void state_variable_aliases(void) {
    int table = T_C_variable_lookup;
    OwnedMap *vars = &native_maps[O_VARIABLES], *syms = &native_maps[O_SYMBOLS];
    OwnerRows prior = state.before[table];
    memset(vars->alias, 0xff, (size_t)(vars->wlen - vars->first) * sizeof *vars->alias);
    bool *used = live_prior_usage(vars);
    for (int64_t i = syms->first; i < syms->wlen; i++) {
        int64_t p = syms->alias[i - syms->first];
        if (p < syms->first || p >= syms->plen || p >= prior.len) continue;
        const uint8_t *w = state_worker_row(table, i, NULL);
        if (!w) continue;
        int64_t a = cell64(w, 0), b = cell64(owner_row(prior, p, 8), 0);
        if (a >= vars->first && b >= vars->first)
            live_alias(vars, used, a, b);
    }
    free(used);
}

static void state_complete_maps(void) {
    state_variable_aliases();
    for (int domain = 0; domain < O_COUNT; domain++) {
        OwnedMap *m = &native_maps[domain];
        int64_t next = m->plen;
        for (int64_t i = 0; i < m->wlen - m->first; i++) {
            if (m->alias[i] < 0) {
                SPARSE_REQUIRE(!map_complete[domain]);
                m->alias[i] = next++;
            } else if (m->alias[i] >= next) {
                SPARSE_REQUIRE(map_complete[domain] && m->alias[i] == next);
                next++;
            }
        }
        state.final[domain] = next;
    }
}

static void row_i64(uint8_t *row, size_t at, int domain) {
    live_set_word(row, at, live_node_id(domain, cell64(row, at)));
}

static void row_i32(uint8_t *row, size_t at, int domain) {
    state_put32(row, at, live_node_id(domain, cell32(row, at)));
}

static int indexed_by(int table) {
    switch (table) {
    case T_C_variable_lookup: case T_C_root_symbols: return O_SYMBOLS;
    case T_C_root_nodes: case T_C_syntax_lookup: case T_C_reparse_body_tok:
    case T_C_node_nonnegative: case T_C_environment_heads: case T_C_effect_lists:
    case T_C_return_root_lists: case T_C_backedges: return O_NODES;
    default: return -1;
    }
}

static int64_t indexed_slot(int table, int domain, int64_t index) {
    int bias = table == T_C_root_symbols ? 9 : 0;
    return live_node_id(domain, index - bias) + bias;
}

static void state_default(int table, uint8_t *out, size_t width) {
    memset(out, table == T_C_backedges || table == T_P_builtin_symbols ? 0 : 0xff, width);
    if (table == T_C_node_nonnegative) live_set_word(out, 0, -2);
    if (table == T_C_effect_lists || table == T_C_return_root_lists) state_put32(out, 16, 0);
}

static size_t state_field_width(int table, size_t at, size_t width) {
    switch (table) {
    case T_P_tokens: return at == 0 ? 8 : at < 28 ? 4 : at == 28 ? 2 : 1;
    case T_P_types: return at < 144 ? 8 : at == 144 ? 1 : (at == 145 || at == 161) ? 8 : 4;
    case T_P_node_extras: return at < 24 ? 4 : 8;
    case T_C_scopes: return at < 56 ? 8 : (at == 60 || at == 61) ? 1 : 4;
    case T_C_variables: return at >= 8 && at < 12 ? 1 : 8;
    case T_C_roots: return 4;
    case T_C_bindings: return at < 24 ? 8 : 1;
    case T_C_environments: return at == 8 || at == 9 || at == 18 ? 1 : 8;
    default: return width == 1 || width == 4 ? width : 8;
    }
}

static void state_scope_names(uint8_t *row);
static void state_relocate(int table, uint8_t *r) {
#define R(at, domain) row_i64(r, at, O_##domain)
#define I(at, domain) row_i32(r, at, O_##domain)
    switch (table) {
    case T_P_tokens: {
        I(8, TEXT);
        int32_t end = cell32(r, 12), start = cell32(r, 16);
        if (end > 0) state_put32(r, 12, live_node_id(O_TEXT, end - 1) + 1);
        state_put32(r, 16, r[30] == 1 && start > 0 ?
                    live_node_id(O_TOKENS, start - 1) + 1 : live_node_id(O_TEXT, start));
        break;
    }
    case T_P_types: {
        int64_t kind = cell64(r, 0);
        R(8, TYPES); R(112, TYPES); R(24, NODES); R(32, NODES); R(128, NODES);
        R(136, NODES); R(48, TOKENS);
        row_i64(r, 104, kind == 8 || kind == 9 ? O_TYPES : O_SYMBOLS);
        break;
    }
    case T_P_symbols:
        R(0, TOKENS); R(8, TYPES); R(16, NODES); R(24, SCOPES); R(48, SYMBOLS);
        R(56, NODES); R(80, SYMBOLS); R(88, SYMBOLS); R(96, SYMBOLS); R(104, NODES);
        break;
    case T_P_builtin_symbols: R(0, SYMBOLS); break;
    case T_P_node_extras: {
        int32_t node = cell32(r, 0);
        if (node <= -2) state_put32(r, 0, -2 - live_node_id(O_NODES, -2 - (int64_t)node));
        I(0, NODES); I(4, NODES); I(8, NODES); I(12, NODES); I(16, TYPES); I(20, NODES);
        break;
    }
    case T_C_scopes:
        state_scope_names(r);
        R(0, SCOPES); R(8, NODES); R(24, NODES); R(32, SCOPES); R(40, VARIABLES);
        for (int off = 62; off < 78; off += 4) I(off, SYMBOLS);
        break;
    case T_C_variables:
        R(0, SYMBOLS); R(12, TYPES); R(20, VARIABLES); R(28, TOKENS); R(36, TOKENS);
        R(44, SYMBOLS); R(52, TOKENS); R(60, FLOW); R(68, FLOW);
        break;
    case T_C_specializations:
        R(0, NODES); R(8, SYMBOLS); R(16, BINDINGS); R(40, SPECS); R(48, SPECS);
        break;
    case T_C_bindings: R(0, NODES); R(8, TYPES); R(16, BINDING_WORK); break;
    case T_C_roots: {
        int64_t value = cell32(r, 0);
        if (value <= -10) state_put32(r, 0, -10 - live_node_id(O_SYMBOLS, -10 - value));
        I(0, NODES); I(4, SYMBOLS); I(12, ROOTS);
        break;
    }
    case T_C_return_roots: R(0, NODES); R(16, SYMBOLS); R(32, RETURNS); break;
    case T_C_effects: R(0, NODES); R(8, SYMBOLS); R(24, EFFECTS); break;
    case T_C_environments: R(0, SYMBOLS); R(10, TYPES); R(19, ENVS); break;
    case T_C_need_frames: R(0, NODES); R(8, FRAMES); break;
    case T_C_need_edges: R(0, NODES); R(8, TOKENS); R(16, FRAMES); break;
    case T_C_variable_lookup: R(0, VARIABLES); break;
    case T_C_root_nodes: case T_C_root_symbols: I(0, ROOTS); break;
    case T_C_syntax_lookup: I(0, SYNTAX); break;
    case T_C_reparse_body_tok: I(0, TOKENS); break;
    case T_C_node_nonnegative: R(0, SYMBOLS); break;
    case T_C_environment_heads: R(0, ENVS); break;
    case T_C_effect_lists: R(0, EFFECTS); R(8, EFFECTS); break;
    case T_C_return_root_lists: R(0, RETURNS); R(8, RETURNS); break;
    case T_C_operation_functions: R(0, NODES); break;
    case T_C_backedges: break;
    default: SPARSE_REQUIRE(false);
    }
#undef R
#undef I
}

static bool rebuilt_field(int table, uint32_t index, size_t at) {
    return (table == T_C_scopes && index == 0 && at == 56) ||
           (table == T_P_symbols && at == 88) ||
           (table == T_C_specializations && at >= 40);
}

static void state_merge_plain(int table, int domain) {
    const SparseDiff *d = &native_shared->tables[table];
    int64_t prefix = sparse_before[table].array.len, prior = state.before[table].len;
    if (!d->count && d->worker_len == prefix) return;
    SPARSE_REQUIRE(d->width > 0 && d->width <= SPARSE_WIDTH && d->worker_len >= prefix);
    int by = indexed_by(table);
    size_t width = (size_t)d->width;
    int64_t size = domain >= 0 ? state.final[domain] : prior;
    if (by >= 0) {
        int bias = table == T_C_root_symbols ? 9 : 0;
        int64_t start = native_maps[by].first + bias;
        if (size < start) size = start < d->worker_len ? start : d->worker_len;
        for (int64_t i = start; i < d->worker_len; i++) {
            int64_t slot = indexed_slot(table, by, i);
            if (slot >= size) size = slot + 1;
        }
    } else if (domain < 0) {
        SPARSE_REQUIRE(prefix == d->worker_len && size == prefix);
    }
    StateRows out = state_size(table, (int64_t)width, size);
    uint8_t empty[SPARSE_WIDTH], changed[SPARSE_WIDTH];
    if (by >= 0) {
        state_default(table, empty, width);
        if (width == 1 || table == T_C_root_nodes || table == T_C_root_symbols ||
            table == T_C_syntax_lookup || table == T_C_reparse_body_tok ||
            table == T_C_variable_lookup || table == T_C_environment_heads) {
            memset(out.data + (size_t)prior * width, empty[0], (size_t)(size - prior) * width);
        } else {
            for (int64_t i = prior; i < size; i++) memcpy(out.data + (size_t)i * width, empty, width);
        }
    }
    const uint8_t *log = native_shared->data + d->mutations;
    const uint8_t *end = native_shared->data + d->appended;
    SPARSE_REQUIRE(d->appended - d->mutations == (size_t)d->count * (4 + 2 * width));
    for (int64_t i = 0; i < d->count; i++) {
        uint32_t index = (uint32_t)cell32(log, 0);
        const uint8_t *old = log + 4, *worker = old + width;
        log += 4 + 2 * width;
        int64_t slot = by >= 0 ? indexed_slot(table, by, index) : index;
        if (by >= 0) {
            int bias = table == T_C_root_symbols ? 9 : 0;
            if (index >= native_maps[by].first + bias && slot < native_maps[by].plen + bias) continue;
        }
        SPARSE_REQUIRE(slot >= 0 && slot < size && index < prefix);
        uint8_t *target = out.data + (size_t)slot * width;
        memcpy(changed, worker, width);
        state_relocate(table, changed);
        if (by >= 0) {
            memcpy(target, changed, width);
            continue;
        }
        for (size_t at = 0; at < width;) {
            size_t field = state_field_width(table, at, width);
            SPARSE_REQUIRE(at + field <= width);
            if (!rebuilt_field(table, index, at) && memcmp(old + at, worker + at, field)) {
                if (memcmp(target + at, old + at, field) && memcmp(target + at, changed + at, field)) {
                    fprintf(stderr, "LIVE_STATE_CONFLICT %d %" PRIu32 " %zu\n", table, index, at);
                    abort();
                }
                memcpy(target + at, changed + at, field);
            }
            at += field;
        }
    }
    SPARSE_REQUIRE(log == end);
    for (int64_t i = prefix; i < d->worker_len; i++, log += width) {
        int64_t slot = by >= 0 ? indexed_slot(table, by, i) : live_node_id(domain, i);
        if (by >= 0) {
            int bias = table == T_C_root_symbols ? 9 : 0;
            if ((i >= native_maps[by].first + bias && slot < native_maps[by].plen + bias) ||
                !memcmp(log, empty, width)) continue;
        } else if (slot < prior) continue;
        SPARSE_REQUIRE(slot >= 0 && slot < size);
        uint8_t *target = out.data + (size_t)slot * width;
        memcpy(target, log, width);
        state_relocate(table, target);
    }
}
