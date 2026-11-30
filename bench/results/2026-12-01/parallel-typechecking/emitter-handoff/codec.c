/* Extended summary for the emitter at the frozen Blot2 boundary. */
enum {
    PEER_EMITTER = 812117,
    PEER_GLOBAL = 0, PEER_FORMAL = 1, PEER_LOCAL = 2,
    PEER_EMITTER_HEADER = 8, PEER_EFFECT_HEADER = 8,
    PEER_S_GLOBAL = 2, PEER_S_PARAMETER = 4,
};
static const int64_t emitter_format = INT64_C(0x474f4f5345454d31);
static const int64_t emitter_checked = 256;
static const int64_t emitter_permitted = INT64_C(256) | INT64_C(8192) |
                                        INT64_C(68719476736) | INT64_C(137438953472);

static int emitter_peer_enabled(int64_t function) {
    return function == PEER_EMITTER && build_peer_mode && getenv("GOOSE_NATIVE_EMITTER_PEER");
}

static OwnerView emitter_owner_view(GRef p, GRef c) {
    return (OwnerView){
        owner_table(p, c, T_P_nodes), owner_table(p, c, T_P_types),
        owner_table(p, c, T_P_symbols), owner_table(p, c, T_C_specializations),
        owner_table(p, c, T_C_bindings), owner_table(p, c, T_C_operation_functions),
        owner_table(p, c, T_P_node_extra_direct), owner_table(p, c, T_P_node_extras),
    };
}

static OwnerKey emitter_owner_key(const OwnerView *view, int64_t function) {
    OwnerKey key = {.valid = false};
    if (function < 0 || function >= view->nodes.len) return key;
    if (function < peer_exchange->node_limit) {
        key.valid = true;
        key_add(&key, STABLE_DECLARE);
        key_add(&key, function);
        return key;
    }
    int64_t limits[O_COUNT] = {
        [O_NODES] = peer_exchange->node_limit,
        [O_TYPES] = peer_exchange->type_limit,
        [O_SYMBOLS] = peer_exchange->symbol_limit,
    };
    for (int64_t i = 0; i < view->specializations.len; ++i) {
        const uint8_t *spec = owner_row(view->specializations, i, 56);
        int64_t symbol = cell64(spec, 8);
        if (symbol < 0 || symbol >= view->symbols.len ||
            cell64(owner_row(view->symbols, symbol, 112), 16) != function)
            continue;
        int64_t original = cell64(spec, 0), first = cell64(spec, 16), count = cell64(spec, 24);
        if (original < 0 || original >= limits[O_NODES] || first < 0 ||
            count < 0 || first > view->bindings.len || count > view->bindings.len - first)
            return key;
        key.valid = true;
        key_add(&key, STABLE_INSTANCE);
        key_add(&key, original);
        for (int64_t j = 0; j < count && key.valid; ++j) {
            const uint8_t *binding = owner_row(view->bindings, first + j, 25);
            int64_t parameter = cell64(binding, 0);
            if (parameter < 0 || parameter >= limits[O_NODES]) {
                key.valid = false;
                break;
            }
            key_add(&key, parameter);
            type_identity(&key, view, limits, cell64(binding, 8), 0, false);
            key_add(&key, binding[24] != 0);
        }
        key_add(&key, INT64_MIN);
        return key;
    }
    return key;
}

static bool emitter_decl_site(OwnerRows tokens, OwnerRows sources, int64_t index,
                              int64_t *file, int64_t *offset) {
    if (index < 0 || index >= tokens.len) return false;
    const uint8_t *token = owner_row(tokens, index, 32);
    uint16_t source;
    memcpy(&source, token + 28, sizeof source);
    if (source >= sources.len) return false;
    const uint8_t *src = owner_row(sources, source, 65);
    int64_t position = (int64_t)cell32(token, 8) - cell64(src, 16);
    if (position < 0 || position >= cell64(src, 24)) return false;
    *file = source;
    *offset = position;
    return true;
}

static int64_t emitter_result_type(OwnerRows types, int64_t type) {
    if (type < 0 || type >= types.len || type >= peer_exchange->type_limit)
        return -1;
    int64_t result = cell64(owner_row(types, type, 173), 8);
    if (result < 0 || result >= types.len || result >= peer_exchange->type_limit)
        return -1;
    const uint8_t *r = owner_row(types, result, 173);
    return cell64(r, 0) == 9 && cell64(r, 24) >= 0 &&
           cell64(r, 24) < peer_exchange->node_limit ? result : -1;
}

static int64_t pack_emitter(int64_t base, GRef p, GRef c, int64_t function, GRef packet) {
    if (!g_fn143868(base, p, c, function)) return 2;
    OwnerView view = emitter_owner_view(p, c);
    OwnerRows tokens = owner_table(p, c, T_P_tokens), sources = owner_table(p, c, T_P_sources);
    OwnerRows lists = owner_table(p, c, T_C_effect_lists), effects = owner_table(p, c, T_C_effects);
    const uint8_t *node = owner_row(view.nodes, function, 64);
    int64_t type = cell32(node, 48), result = emitter_result_type(view.types, type);
    if (!(cell64(node, 8) & emitter_checked)) return 3;
    if (result < 0) {
        int64_t actual = type >= 0 && type < view.types.len ?
                         cell64(owner_row(view.types, type, 173), 8) : -1;
        fprintf(stderr, "LIVE_EMITTER_RESULT producer %" PRId64 " %" PRId64
                " %" PRId64 "\n", type, actual, peer_exchange->type_limit);
        return 40;
    }
    int64_t words[PEER_MAX] = {
        emitter_format, function, cell32(node, 20), type, cell64(node, 8), result, 0, 0,
    };
    size_t used = PEER_EMITTER_HEADER;
    for (int64_t formal = cell32(node, 24); formal >= 0;) {
        if (formal >= view.nodes.len || used == PEER_MAX) return 4;
        const uint8_t *f = owner_row(view.nodes, formal, 64);
        int64_t formal_type = cell32(f, 48), symbol = cell32(f, 52);
        if (formal_type < 0 || formal_type >= peer_exchange->type_limit || symbol < 0) return 4;
        words[used++] = formal_type;
        words[6]++;
        formal = cell32(f, 32);
    }
    int64_t effect = function < lists.len ? cell64(owner_row(lists, function, 20), 0) : -1;
    while (effect >= 0) {
        if (effect >= effects.len || PEER_MAX - used < PEER_EFFECT_HEADER) return 41;
        const uint8_t *e = owner_row(effects, effect, 32);
        int64_t root = cell64(e, 8), kind = cell64(e, 16);
        if (root < 0 || root >= view.symbols.len || kind < 0 || kind > 7) return 41;
        const uint8_t *s = owner_row(view.symbols, root, 112);
        int64_t flags = cell64(s, 40), scope = cell64(s, 56);
        int64_t slot = cell64(s, 32), value_type = cell64(s, 8);
        if (value_type < 0 || value_type >= peer_exchange->type_limit) return 41;
        int64_t row[PEER_EFFECT_HEADER] = {0, 0, value_type, kind, -1, -1, flags, 0};
        OwnerKey owner = {0};
        if ((flags & PEER_S_GLOBAL) && root < peer_exchange->symbol_limit) {
            row[0] = PEER_GLOBAL;
            row[1] = root;
        } else if (scope == function && (flags & PEER_S_PARAMETER)) {
            row[0] = PEER_FORMAL;
            row[1] = slot;
        } else if (scope >= 0 && slot >= 0 && !(flags & PEER_S_GLOBAL) &&
                   emitter_decl_site(tokens, sources, cell64(s, 0), &row[4], &row[5])) {
            owner = emitter_owner_key(&view, scope);
            fprintf(stderr, "LIVE_EMITTER_LOCAL producer %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRId64 " %u %u\n",
                    root, scope, slot, kind, value_type, owner.valid, owner.count);
            if (!owner.valid || PEER_MAX - used - PEER_EFFECT_HEADER < owner.count) return 42;
            row[0] = PEER_LOCAL;
            row[1] = slot;
            row[7] = owner.count;
        } else return 42;
        memcpy(words + used, row, sizeof row);
        used += PEER_EFFECT_HEADER;
        memcpy(words + used, owner.word, owner.count * sizeof *words);
        used += owner.count;
        words[7]++;
        int64_t next = cell64(e, 24);
        if (next >= 0 && next <= effect) return 41;
        effect = next;
    }
    g_reserve(packet, 3, -1, 0, sizeof *words, (int64_t)used);
    g_set_len(packet, 3, -1, 0, (int64_t)used);
    memcpy((uint8_t *)owner_rows(packet).data, words, used * sizeof *words);
    return 0;
}

static int64_t resolve_emitter_local(const OwnerView *view, OwnerRows tokens, OwnerRows sources,
                                     const int64_t *row, const int64_t *key) {
    int64_t match = -1;
    for (int64_t i = 0; i < view->symbols.len; ++i) {
        const uint8_t *candidate = owner_row(view->symbols, i, 112);
        if (cell64(candidate, 32) != row[1] || cell64(candidate, 8) != row[2] ||
            cell64(candidate, 40) != row[6]) continue;
        int64_t file, offset;
        if (!emitter_decl_site(tokens, sources, cell64(candidate, 0), &file, &offset) ||
            file != row[4] || offset != row[5]) continue;
        OwnerKey owner = emitter_owner_key(view, cell64(candidate, 56));
        if (!owner.valid || owner.count != row[7] ||
            memcmp(owner.word, key, owner.count * sizeof *key)) continue;
        if (match >= 0) return -1;
        match = i;
    }
    fprintf(stderr, "LIVE_EMITTER_LOCAL worker %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 "\n", row[1], row[2], row[4], row[5], match);
    return match;
}

static g_t1 read_emitter(int64_t base, GRef p, GRef c, int64_t function, int64_t route) {
    int64_t packet[PEER_MAX];
    int64_t used = gt_peer_recv(route, (GForeignSlice){packet, PEER_MAX});
    if (used < PEER_EMITTER_HEADER || packet[0] != emitter_format || packet[1] != function) {
        gt_peer_reject(route, 43, used, PEER_EMITTER_HEADER);
        return 0;
    }
    if (!g_fn143868(base, p, c, function)) {
        gt_peer_reject(route, 44, function, 0);
        return 0;
    }
    OwnerView view = emitter_owner_view(p, c);
    OwnerRows lists = owner_table(p, c, T_C_effect_lists);
    const uint8_t *node = owner_row(view.nodes, function, 64);
    int64_t type = cell32(node, 48), result = emitter_result_type(view.types, type);
    if (packet[2] != cell32(node, 20) || packet[3] != type || result < 0 || packet[5] != result ||
        !(packet[4] & emitter_checked) ||
        ((packet[4] ^ cell64(node, 8)) & ~emitter_permitted) ||
        (function < lists.len && cell64(owner_row(lists, function, 20), 0) >= 0)) {
        gt_peer_reject(route, 45, result, packet[5]);
        return 0;
    }
    int64_t parameters[PEER_MAX];
    int64_t roots[PEER_MAX / PEER_EFFECT_HEADER];
    int64_t kinds[PEER_MAX / PEER_EFFECT_HEADER];
    int64_t param_count = packet[6], count = packet[7];
    if (param_count < 0 || param_count > used - PEER_EMITTER_HEADER ||
        count < 0 || count > (used - PEER_EMITTER_HEADER - param_count) / PEER_EFFECT_HEADER) {
        gt_peer_reject(route, 46, param_count, count);
        return 0;
    }
    int64_t formal = cell32(node, 24);
    for (int64_t i = 0; i < param_count; ++i) {
        if (formal < 0 || formal >= view.nodes.len) {
            gt_peer_reject(route, 47, formal, i);
            return 0;
        }
        const uint8_t *row = owner_row(view.nodes, formal, 64);
        int64_t symbol = cell32(row, 52);
        if (symbol < 0 || cell32(row, 48) != packet[PEER_EMITTER_HEADER + i]) {
            gt_peer_reject(route, 47, formal, i);
            return 0;
        }
        parameters[i] = symbol;
        formal = cell32(row, 32);
    }
    if (formal >= 0) {
        gt_peer_reject(route, 47, formal, param_count);
        return 0;
    }
    OwnerRows tokens = owner_table(p, c, T_P_tokens), sources = owner_table(p, c, T_P_sources);
    int64_t at = PEER_EMITTER_HEADER + param_count;
    for (int64_t i = 0; i < count; ++i) {
        if (used - at < PEER_EFFECT_HEADER) {
            gt_peer_reject(route, 48, at, used);
            return 0;
        }
        const int64_t *row = packet + at;
        at += PEER_EFFECT_HEADER;
        if (row[7] < 0 || row[7] > KEY_WORDS || row[7] > used - at ||
            row[3] < 0 || row[3] > 7) {
            gt_peer_reject(route, 48, at, used);
            return 0;
        }
        int64_t root = -1;
        if (row[0] == PEER_GLOBAL && row[1] >= 0 && row[1] < peer_exchange->symbol_limit && !row[7])
            root = row[1];
        else if (row[0] == PEER_FORMAL && row[1] >= 0 && row[1] < param_count && !row[7])
            root = parameters[row[1]];
        else if (row[0] == PEER_LOCAL && row[7])
            root = resolve_emitter_local(&view, tokens, sources, row, packet + at);
        if (root < 0 || root >= view.symbols.len) {
            gt_peer_reject(route, 49, row[0], row[1]);
            return 0;
        }
        const uint8_t *s = owner_row(view.symbols, root, 112);
        if (cell64(s, 8) != row[2] ||
            (row[0] == PEER_GLOBAL && !(cell64(s, 40) & PEER_S_GLOBAL)) ||
            (row[0] == PEER_FORMAL && (!(cell64(s, 40) & PEER_S_PARAMETER) ||
                                      cell64(s, 56) != function))) {
            gt_peer_reject(route, 50, root, row[2]);
            return 0;
        }
        roots[i] = root;
        kinds[i] = row[3];
        at += row[7];
    }
    if (at != used) {
        gt_peer_reject(route, 48, at, used);
        return 0;
    }

    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    int64_t caller = checker->C_function_node;
    checker->C_function_node = function;
    for (int64_t i = 0; i < count; ++i)
        g_fn54486(base + 2, p, c, roots[i], kinds[i]);
    checker->C_function_node = caller;
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    live_set_word((uint8_t *)owner_row(nodes, function, 64), 8, packet[4]);
    gt_peer_applied(route, count);
    return 1;
}
