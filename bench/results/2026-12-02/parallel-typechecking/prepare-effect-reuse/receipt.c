/* Ready-only ordered effects for a bounded set of bodies on the Blot2 cut. */
enum { EFFECT_RECEIPT_HEADER = 7, EFFECT_RECEIPT_LIMIT = 1024 };
enum { EFFECT_INHERITED, EFFECT_FORMAL, EFFECT_DECLARATION };
static const int64_t effect_receipt_magic = INT64_C(0x474f4f5345524631);
static const int64_t effect_receipt_flags = INT64_C(256) | INT64_C(8192) |
    INT64_C(68719476736) | INT64_C(137438953472);

static bool effect_receipt_selected(int64_t token) {
    if (!getenv("GOOSE_DISPATCH_EFFECT_RECEIPT")) return false;
    switch (token) {
        case 769533: case 769628: case 775933: case 776384:
        case 774401: case 774568: case 773093: case 773411:
            return true;
        default: return false;
    }
}

static bool return_receipt_selected(int64_t token) {
    return token == 774401 && getenv("GOOSE_DISPATCH_RETURN_RECEIPT") != NULL;
}

static bool effect_receipt_shape(int64_t base, GRef p, GRef c, int64_t fn, int64_t token) {
    effect_receipt_return_shape = return_receipt_selected(token);
    const bool safe = g_fn143868(base, p, c, fn);
    effect_receipt_return_shape = false;
    return safe;
}

static bool effect_receipt_pack_return(const OwnerView *view, int64_t fn,
                                       const uint8_t *row, int64_t *wire) {
    const int64_t root = cell64(row, 16);
    wire[0] = cell64(row, 8);
    wire[1] = cell64(row, 24);
    wire[2] = -1; /* Sentinel. Inherited global and formal use the effect tags. */
    wire[3] = root;
    wire[4] = -1;
    if (cell64(row, 0) != fn || wire[0] < 0 || wire[1] < 0 || wire[1] > 7 ||
        root < -2 || root >= view->symbols.len) return false;
    if (root < 0) return true;
    const FrontierSymbol key = frontier_symbol(owner_row(view->symbols, root, 112), root);
    wire[4] = key.type;
    if ((key.flags & 2) && root < peer_exchange->symbol_limit &&
        key.type >= 0 && key.type < peer_exchange->type_limit) {
        wire[2] = EFFECT_INHERITED;
        return true;
    }
    if ((key.flags & 4) && key.owner == fn && key.slot >= 0 && key.type >= 0) {
        wire[2] = EFFECT_FORMAL;
        wire[3] = key.slot;
        return true;
    }
    return false;
}

static void effect_receipt_publish(int64_t base, GRef p, GRef c, int64_t fn,
                                  int64_t errors, int64_t warnings, int64_t route) {
    int64_t reason = 0;
    int64_t packet[PEER_MAX];
    size_t used = EFFECT_RECEIPT_HEADER;
    const OwnerView view = sibling_owner_view(p, c);
    const uint8_t *node = owner_row(view.nodes, fn, 64);
    const int64_t type = cell32(node, 48), flags = cell64(node, 8);
    if (owner_table(p, c, T_P_diagnostics).len != errors ||
        owner_table(p, c, T_P_warnings).len != warnings) {
        reason = 1;
    } else if (!effect_receipt_shape(base, p, c, fn, cell32(node, 20))) {
        reason = 2;
    } else if (!(flags & 256) || type < 0 || type >= view.types.len) {
        reason = 3;
    }
    int64_t result = -1;
    if (!reason) {
        const uint8_t *signature = owner_row(view.types, type, 173);
        result = cell64(signature, 8);
        if (cell64(signature, 0) != 10 || result < 0 || result >= view.types.len)
            reason = 4;
    }
    const OwnerRows heads = owner_table(p, c, T_C_effect_lists);
    const OwnerRows effects = owner_table(p, c, T_C_effects);
    int64_t records = 0, inherited = 0, late = 0;
    for (int64_t at = frontier_list_head(heads, fn); !reason && at >= 0; ++records) {
        if (records == EFFECT_RECEIPT_LIMIT || at >= effects.len || PEER_MAX - used < 4) {
            reason = 5;
            break;
        }
        const uint8_t *effect = owner_row(effects, at, 32);
        const int64_t root = cell64(effect, 8), kind = cell64(effect, 16);
        if (root < 0 || root >= view.symbols.len || kind < 0 || kind > 7) {
            reason = 5;
            break;
        }
        const FrontierSymbol key = frontier_symbol(owner_row(view.symbols, root, 112), root);
        /* IDs from the common snapshot also check the source declaration identity.
           Formals use the already validated function signature. */
        const bool formal = key.owner == fn && (key.flags & 4);
        const bool shared = root < peer_exchange->symbol_limit;
        const int64_t root_kind = formal ? EFFECT_FORMAL :
            shared && (key.flags & 2) ? EFFECT_INHERITED : EFFECT_DECLARATION;
        if (!formal && !shared && (!frontier_symbol_inherited(&key) || PEER_MAX - used < 9)) {
            reason = 5;
            break;
        }
        if (!formal && (key.type < 0 || key.type >= peer_exchange->type_limit)) {
            reason = 5;
            break;
        }
        packet[used++] = root_kind;
        packet[used++] = kind;
        packet[used++] = root_kind == EFFECT_FORMAL ? key.slot : root;
        packet[used++] = key.type;
        if (root_kind == EFFECT_DECLARATION) {
            if (PEER_MAX - used < 5) { reason = 5; break; }
            packet[used++] = key.name;
            packet[used++] = key.node;
            packet[used++] = key.slot;
            packet[used++] = key.flags;
            packet[used++] = key.owner;
            inherited += shared;
            late += !shared;
        }
        const int64_t next = cell64(effect, 24);
        if (next >= 0 && next <= at) reason = 5;
        at = next;
    }
    int64_t returns = 0;
    const OwnerRows links = owner_table(p, c, T_C_return_root_lists);
    const OwnerRows rows = owner_table(p, c, T_C_return_roots);
    for (int64_t at = frontier_list_head(links, fn); !reason && at >= 0; ++returns) {
        if (!return_receipt_selected(cell32(node, 20)) || at >= rows.len ||
            PEER_MAX - used < 5 ||
            !effect_receipt_pack_return(&view, fn, owner_row(rows, at, 40), packet + used)) {
            reason = 6;
            if (getenv("GOOSE_DISPATCH_TRACE_EFFECT_ROOTS") && at < rows.len) {
                const uint8_t *row = owner_row(rows, at, 40);
                fprintf(stderr, "LIVE_RETURN_RECEIPT_ROOT %" PRId64 " %" PRId64
                        " %" PRId64 " %" PRId64 "\n", fn, cell64(row, 8),
                        cell64(row, 16), cell64(row, 24));
            }
            break;
        }
        used += 5;
        const int64_t next = cell64(owner_row(rows, at, 40), 32);
        if (next >= 0 && next <= at) reason = 6;
        at = next;
    }
    packet[0] = effect_receipt_magic;
    packet[1] = fn;
    packet[2] = cell32(node, 20);
    packet[3] = flags;
    packet[4] = result;
    packet[5] = records;
    packet[6] = returns;
    gt_peer_send(route, (GForeignSlice){packet, reason ? 0 : (int64_t)used}, reason);
    if (getenv("GOOSE_DISPATCH_TRACE_EFFECT_ROOTS"))
        fprintf(stderr, "LIVE_EFFECT_RECEIPT_SEND %" PRId64 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                packet[2], fn, reason, records, inherited, late, returns);
    if (reason) trace_sibling_roots(p, c, fn, route, reason);
}

static int64_t effect_receipt_root(const OwnerView *view, int64_t id, const FrontierSymbol *key) {
    if (id < 0) return -1;
    if (id < peer_exchange->symbol_limit)
        return id < view->symbols.len && frontier_match_symbol(key, owner_row(view->symbols, id, 112))
            ? id : -1;
    if (!frontier_symbol_inherited(key)) return -1;

    /* Only consider the declarations validated by the preceding ordered receipt. */
    int64_t match = -1;
    for (size_t i = 0; i < frontier_materialized_count; ++i) {
        const FrontierSymbol *known = frontier_materialized[i];
        if (!frontier_match_symbol(key, known->snapshot)) continue;
        if (known->local < peer_exchange->symbol_limit || known->local >= view->symbols.len ||
            !frontier_match_symbol(key, owner_row(view->symbols, known->local, 112))) return -1;
        if (match >= 0 && match != known->local) return -1;
        match = known->local;
    }
    return match;
}

static g_t1 effect_receipt_install(int64_t base, GRef p, GRef c, int64_t fn, int64_t route) {
    int64_t packet[PEER_MAX];
    const int64_t used = gt_peer_recv(route, (GForeignSlice){packet, PEER_MAX});
    if (used < EFFECT_RECEIPT_HEADER || packet[0] != effect_receipt_magic ||
        packet[1] != peer_slot(route)->producer || !effect_receipt_shape(base, p, c, fn, packet[2])) {
        gt_peer_reject(route, 61, used, fn);
        return 0;
    }

    const OwnerView view = sibling_owner_view(p, c);
    const uint8_t *node = owner_row(view.nodes, fn, 64);
    const int64_t type = cell32(node, 48), flags = cell64(node, 8);
    if (packet[2] != cell32(node, 20) || !(packet[3] & 256) || flags & 256 ||
        ((flags ^ packet[3]) & ~effect_receipt_flags) || type < 0 || type >= view.types.len ||
        packet[5] < 0 || packet[5] > EFFECT_RECEIPT_LIMIT) {
        gt_peer_reject(route, 62, flags, packet[3]);
        return 0;
    }
    const uint8_t *signature = owner_row(view.types, type, 173);
    const int64_t result = cell64(signature, 8);
    /* Inferred signatures take the ordinary checker path. */
    if (cell64(signature, 0) != 10 || result < 0 || packet[4] < 0 ||
        (result != packet[4] && (result < peer_exchange->type_limit ||
          packet[4] < peer_exchange->type_limit || route <= PEER_SLOTS))) {
        gt_peer_reject(route, 63, result, packet[4]);
        return 0;
    }

    int64_t formals[SIBLING_FORMALS];
    size_t formal_count = 0;
    for (int64_t at = cell32(node, 24); at >= 0;) {
        if (at >= view.nodes.len || formal_count == SIBLING_FORMALS) return 0;
        const uint8_t *formal = owner_row(view.nodes, at, 64);
        formals[formal_count++] = cell32(formal, 52);
        at = cell32(formal, 32);
    }
    int64_t roots[EFFECT_RECEIPT_LIMIT], kinds[EFFECT_RECEIPT_LIMIT];
    const int64_t count = packet[5];
    int64_t at = EFFECT_RECEIPT_HEADER, inherited = 0, late = 0;
    for (int64_t i = 0; i < count; ++i) {
        if (used - at < 4) return 0;
        const int64_t root_kind = packet[at++], kind = packet[at++];
        const int64_t id = packet[at++], type_id = packet[at++];
        int64_t root = -1;
        if (root_kind == EFFECT_FORMAL && id >= 0 && (size_t)id < formal_count) {
            root = formals[id];
            if (root >= 0 && root < view.symbols.len) {
                const uint8_t *symbol = owner_row(view.symbols, root, 112);
                if (cell64(symbol, 56) != fn || !(cell64(symbol, 40) & 4) ||
                    cell64(symbol, 32) != id ||
                    (type_id != cell64(symbol, 8) &&
                     (route <= PEER_SLOTS || type_id < peer_exchange->type_limit ||
                      cell64(symbol, 8) < peer_exchange->type_limit))) return 0;
            }
        } else if (root_kind == EFFECT_INHERITED && id >= 0 && id < peer_exchange->symbol_limit) {
            root = id;
            if (root >= view.symbols.len) return 0;
            const uint8_t *symbol = owner_row(view.symbols, root, 112);
            if (!(cell64(symbol, 40) & 2) || cell64(symbol, 8) != type_id) return 0;
        } else if (root_kind == EFFECT_DECLARATION && used - at >= 5) {
            FrontierSymbol key = {.type = type_id, .name = packet[at], .node = packet[at + 1],
                .slot = packet[at + 2], .flags = packet[at + 3], .owner = packet[at + 4]};
            at += 5;
            root = effect_receipt_root(&view, id, &key);
            inherited += id < peer_exchange->symbol_limit;
            late += id >= peer_exchange->symbol_limit;
        }
        if (root < 0 || root >= view.symbols.len || kind < 0 || kind > 7) {
            gt_peer_reject(route, 64, root_kind, id);
            return 0;
        }
        roots[i] = root;
        kinds[i] = kind;
    }
    const int64_t return_count = packet[6];
    if (return_count < 0 || return_count > (used - at) / 5 ||
        used - at != return_count * 5 ||
        (return_count && !return_receipt_selected(packet[2]))) return 0;
    g_t163 returned[PEER_MAX / 5];
    const OwnerRows return_links = owner_table(p, c, T_C_return_root_lists);
    const OwnerRows return_rows = owner_table(p, c, T_C_return_roots);
    int64_t return_prior = frontier_list_head(return_links, fn);
    int64_t return_prefix = 0;
    for (int64_t i = 0; i < return_count; ++i, at += 5) {
        const int64_t *wire = packet + at;
        int64_t root = -3;
        if (wire[2] == -1 && wire[3] >= -2 && wire[3] < 0 && wire[4] == -1) root = wire[3];
        if (wire[2] == EFFECT_INHERITED && wire[3] >= 0 && wire[3] < peer_exchange->symbol_limit)
            root = wire[3];
        if (wire[2] == EFFECT_FORMAL && wire[3] >= 0 && (size_t)wire[3] < formal_count)
            root = formals[wire[3]];
        if (root < -2 || root >= view.symbols.len || wire[0] < 0 || wire[1] < 0 || wire[1] > 7)
            return 0;
        if (root >= 0) {
            const uint8_t *symbol = owner_row(view.symbols, root, 112);
            const int64_t root_type = cell64(symbol, 8);
            if (wire[2] == EFFECT_INHERITED) {
                if (!(cell64(symbol, 40) & 2) || root_type != wire[4]) return 0;
            } else if (!(cell64(symbol, 40) & 4) || cell64(symbol, 56) != fn ||
                       cell64(symbol, 32) != wire[3] ||
                       (root_type != wire[4] &&
                        (route <= PEER_SLOTS || root_type < peer_exchange->type_limit ||
                         wire[4] < peer_exchange->type_limit))) return 0;
        } else if (wire[2] != -1) return 0;
        returned[i] = (g_t163){fn, wire[0], root, wire[1], -1};
        if (return_prior >= 0) {
            if (return_prior >= return_rows.len) return 0;
            const uint8_t *existing = owner_row(return_rows, return_prior, 40);
            if (memcmp(existing, &returned[i], 32)) return 0;
            const int64_t next = cell64(existing, 32);
            if (next >= 0 && next <= return_prior) return 0;
            return_prior = next;
            ++return_prefix;
        }
    }
    if (return_prior >= 0) return 0;

    /* Confirm any work already recorded on this function is an exact prefix. */
    const OwnerRows heads = owner_table(p, c, T_C_effect_lists);
    const OwnerRows effects = owner_table(p, c, T_C_effects);
    size_t prefix = 0;
    for (int64_t row = frontier_list_head(heads, fn); row >= 0; ++prefix) {
        if (prefix == (size_t)count || row >= effects.len) return 0;
        const uint8_t *effect = owner_row(effects, row, 32);
        if (cell64(effect, 8) != roots[prefix] || cell64(effect, 16) != kinds[prefix]) {
            gt_peer_reject(route, 65, row, roots[prefix]);
            return 0;
        }
        row = cell64(effect, 24);
    }

    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    const int64_t caller = checker->C_function_node;
    checker->C_function_node = fn;
    for (int64_t i = (int64_t)prefix; i < count; ++i)
        g_fn54486(base + 2, p, c, roots[i], kinds[i]);
    checker->C_function_node = caller;
    for (int64_t i = return_prefix; i < return_count; ++i)
        g_fn103193(base + 2, c, returned[i]);
    live_set_word((uint8_t *)owner_row(view.nodes, fn, 64), 8, packet[3]);
    gt_peer_applied(route, count);
    fprintf(stderr, "LIVE_EFFECT_RECEIPT_APPLY %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            packet[2], fn, count, inherited, late, return_count);
    return 1;
}
