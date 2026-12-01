static bool replaying_local_owner;

static int64_t replay_binding_type(const OwnerView *view, const int64_t *key, int64_t count) {
    if (count < 4 || key[count - 2] != 0 || key[count - 1] != INT64_MIN) return -1;
    const int64_t limits[O_COUNT] = {
        [O_NODES] = receipt_node_limit,
        [O_TYPES] = receipt_type_limit,
        [O_SYMBOLS] = receipt_symbol_limit,
    };
    int64_t result = -1;
    for (int64_t candidate = 0; candidate < view->types.len && candidate < receipt_type_limit; ++candidate) {
        if (cell64(owner_row(view->types, candidate, 173), 0) != key[0]) continue;
        OwnerKey identity = {.valid = true};
        type_identity(&identity, view, limits, candidate, 0, false);
        if (!identity.valid || identity.count != count - 2 ||
            memcmp(identity.word, key, (size_t)identity.count * sizeof *key)) continue;
        if (result >= 0) return -2;
        result = candidate;
    }
    return result;
}

static bool replay_local_owner(int64_t base, GRef p, GRef c, int64_t peer,
                               const OwnerView *view, const int64_t *row, const int64_t *key) {
    if (replaying_local_owner || row[7] < 6 || key[0] != STABLE_INSTANCE) return false;
    const int64_t original = key[1], parameter = key[2];
    if (original < 0 || original >= receipt_node_limit || original >= view->nodes.len ||
        parameter < 0 || parameter >= receipt_node_limit || parameter >= view->nodes.len) return false;
    const g_t17 target = look_node((DeltaProgram *)g_address(p), original);
    if (target.f2 != 3 || !(target.f1 & 128) || target.f3 < 0 ||
        target.f11 < 0 || target.f11 >= view->symbols.len ||
        cell64(owner_row(view->symbols, target.f11, 112), 56) >= 0 ||
        g_fn94813(base, c, original) >= 0) return false;
    const int64_t value = replay_binding_type(view, key + 3, row[7] - 3);
    fprintf(stderr, "LIVE_PEER_REPLAY_BINDING %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 "\n", peer, original, parameter, value, row[7]);
    if (value < 0) return false;
    const int64_t diagnostics = owner_table(p, c, T_P_diagnostics).len;
    const int64_t specs = view->specializations.len;
    const int64_t frames = owner_table(p, c, T_C_need_frames).len;
    const GRef work = ((DeltaChecker *)g_address(c))->C_binding_work;
    const OwnerRows binding_work = owner_rows(work);
    if (binding_work.width != sizeof(g_t152)) return false;
    const int64_t item = binding_work.len;
    const g_t152 binding = {parameter, value, -1, 0};
    g_reserve(work, 3, -1, 0, sizeof binding, item + 1);
    g_set_len(work, 3, -1, 0, item + 1);
    OwnerRows current_work = owner_rows(work);
    memcpy((uint8_t *)owner_row(current_work, item, sizeof binding), &binding, sizeof binding);
    g_t153 list = {item, item, 1};

    const uint64_t start = delta_ns();
    replaying_local_owner = true;
    const int64_t symbol = g_fn96308(base + 2, p, c, original, g_ref(&list), target.f3);
    replaying_local_owner = false;
    set_receipt_limits(peer);
    const int64_t added_diagnostics = owner_table(p, c, T_P_diagnostics).len - diagnostics;
    const OwnerView after = emitter_owner_view(p, c);
    fprintf(stderr, "LIVE_PEER_REPLAY_OWNER %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRIu64 "\n",
            peer, original, symbol, after.specializations.len - specs,
            owner_table(p, c, T_C_need_frames).len - frames, added_diagnostics, delta_ns() - start);
    if (symbol < 0 || symbol >= after.symbols.len || added_diagnostics) return false;
    const int64_t owner = cell64(owner_row(after.symbols, symbol, 112), 16);
    const OwnerKey actual = emitter_owner_key(&after, owner);
    return actual.valid && actual.count == row[7] &&
           !memcmp(actual.word, key, (size_t)actual.count * sizeof *key);
}
