typedef struct {
    PeerSlot slot;
    int64_t original;
    OwnerKey specialization, signature;
} KeyedPeer;

static KeyedPeer *keyed_peer;

static void keyed_peer_create(void) {
    if (!direct_build_mode) return;
    const char *selected = getenv("GOOSE_NATIVE_KEYED_ORIGINAL");
    if (!selected) return;
    char *end;
    const int64_t original = strtoll(selected, &end, 10);
    if (end == selected || *end || original < 0) abort();
    keyed_peer = mmap(NULL, sizeof *keyed_peer, PROT_READ | PROT_WRITE,
                      MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (keyed_peer == MAP_FAILED || sem_init(&keyed_peer->slot.ready, 1, 0)) abort();
    keyed_peer->original = original;
    keyed_peer->slot.applied = -1;
    keyed_peer->slot.producer = -1;
    keyed_peer->slot.worker = -1;
}

static PeerSlot *keyed_peer_slot(void) {
    if (!keyed_peer) abort();
    return &keyed_peer->slot;
}

static bool keyed_same(const OwnerKey *a, const OwnerKey *b) {
    return a->valid && b->valid && a->count == b->count &&
           !memcmp(a->word, b->word, (size_t)a->count * sizeof *a->word);
}

static OwnerKey keyed_signature(const OwnerView *view, int64_t function) {
    const uint8_t *node = owner_row(view->nodes, function, 64);
    const int64_t type = cell32(node, 48);
    OwnerKey key = {.valid = type >= 0 && type < view->types.len};
    if (!key.valid) return key;
    const int64_t limits[O_COUNT] = {
        [O_NODES] = peer_exchange->node_limit,
        [O_TYPES] = peer_exchange->type_limit,
        [O_SYMBOLS] = peer_exchange->symbol_limit,
    };
    const uint8_t *signature = owner_row(view->types, type, 173);
    int64_t result = cell64(signature, 8);
    if (result < 0 || result >= view->types.len) {
        key.valid = false;
        return key;
    }
    type_identity(&key, view, limits, result, 0, false);
    for (int64_t formal = cell32(node, 24); formal >= 0 && key.valid;) {
        if (formal >= view->nodes.len) {
            key.valid = false;
            break;
        }
        const uint8_t *row = owner_row(view->nodes, formal, 64);
        const int64_t t = cell32(row, 48);
        if (t < 0 || t >= view->types.len) {
            key.valid = false;
            break;
        }
        type_identity(&key, view, limits, t, 0, false);
        formal = cell32(row, 32);
    }
    return key;
}

static OwnerKey keyed_identity(const OwnerView *view, int64_t function) {
    const int64_t nodes = receipt_node_limit, types = receipt_type_limit, symbols = receipt_symbol_limit;
    receipt_node_limit = peer_exchange->node_limit;
    receipt_type_limit = peer_exchange->type_limit;
    receipt_symbol_limit = peer_exchange->symbol_limit;
    const OwnerKey key = emitter_owner_key(view, function);
    receipt_node_limit = nodes;
    receipt_type_limit = types;
    receipt_symbol_limit = symbols;
    return key;
}

static bool keyed_peer_validate(GRef p, GRef c, int64_t function) {
    const OwnerView view = emitter_owner_view(p, c);
    const bool structural = structural_instance_keys;
    structural_instance_keys = true;
    const OwnerKey specialization = keyed_identity(&view, function);
    const OwnerKey signature = keyed_signature(&view, function);
    structural_instance_keys = structural;
    const bool key_matches = keyed_same(&specialization, &keyed_peer->specialization);
    const bool signature_matches = keyed_same(&signature, &keyed_peer->signature);
    fprintf(stderr, "LIVE_KEYED_MATCH %" PRId64 " %" PRId64 " %d %d %d %u %u\n", function,
            keyed_peer->slot.producer, key_matches, signature_matches, signature.valid,
            signature.count, keyed_peer->signature.count);
    return key_matches && signature_matches;
}

/* Return -1 after applying a receipt, zero for an ordinary check, and
   the diagnostic count plus one if this body has the producer ticket. */
static int64_t keyed_peer_enter(int64_t base, GRef p, GRef c, int64_t original, int64_t function) {
    if (!keyed_cut_active || !keyed_peer || keyed_peer->original != original ||
        function < peer_exchange->node_limit || keyed_codec_function >= 0 ||
        (delta_child && !build_peer_consumer)) return 0;
    PeerSlot *slot = &keyed_peer->slot;
    if (delta_child) {
        if (slot->requested) return 0;
        slot->worker = function;
        __atomic_store_n(&slot->requested, delta_ns(), __ATOMIC_RELEASE);
        keyed_codec_function = function;
        const g_t1 applied = read_emitter(base, p, c, function, KEYED_ROUTE);
        keyed_codec_function = -1;
        return applied ? -1 : 0;
    }
    if (slot->producer_start) return 0;
    const OwnerView view = emitter_owner_view(p, c);
    const bool structural = structural_instance_keys;
    structural_instance_keys = true;
    keyed_peer->specialization = keyed_identity(&view, function);
    keyed_peer->signature = keyed_signature(&view, function);
    structural_instance_keys = structural;
    fprintf(stderr, "LIVE_KEYED_PRODUCER %" PRId64 " %d %u %d %u\n", function,
            keyed_peer->specialization.valid, keyed_peer->specialization.count,
            keyed_peer->signature.valid, keyed_peer->signature.count);
    slot->producer = function;
    __atomic_store_n(&slot->producer_start, delta_ns(), __ATOMIC_RELEASE);
    return owner_table(p, c, T_P_diagnostics).len + 1;
}

static void keyed_peer_finish(int64_t base, GRef p, GRef c, int64_t function, int64_t ticket) {
    if (!ticket) return;
    int64_t reason = 56;
    GArray packet = {0};
    GRef buffer = g_ref(&packet);
    if (ticket == owner_table(p, c, T_P_diagnostics).len + 1 &&
        keyed_peer->specialization.valid && keyed_peer->signature.valid) {
        g_init_324(buffer, base);
        keyed_codec_function = function;
        reason = pack_emitter(base, p, c, function, buffer);
        keyed_codec_function = -1;
    }
    const GForeignSlice words = {packet.data, packet.len};
    gt_peer_send(KEYED_ROUTE, words, reason);
}

static void keyed_peer_report(void) {
    if (!keyed_peer) return;
    const PeerSlot *s = &keyed_peer->slot;
    fprintf(stderr, "LIVE_KEYED_SLOT %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            s->producer, s->worker, s->result.reason, s->result.count, s->applied,
            s->reject[0], s->reject[1], s->reject[2]);
}
