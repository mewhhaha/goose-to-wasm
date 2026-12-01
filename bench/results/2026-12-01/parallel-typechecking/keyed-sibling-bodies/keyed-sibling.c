/* A complete-worker receipt names one specialization by declaration and
 * bindings. Its local IDs are translated only after both keys agree. */
enum { SIBLING_BODY_SLOTS = 96, SIBLING_FORMALS = 16 };

typedef struct {
    PeerSlot peer;
    OwnerKey binding, signature;
    int64_t token;
} SiblingBodySlot;

typedef struct {
    size_t count;
    SiblingBodySlot slots[SIBLING_BODY_SLOTS];
} SiblingBodies;

static SiblingBodies *sibling_bodies;
static int64_t sibling_body_tokens[16];
static size_t sibling_body_token_count;
static bool sibling_body_install;
static int64_t sibling_shape_node = -1, sibling_shape_symbol = -1, sibling_shape_types;
static GRef sibling_install_p, sibling_install_c;

static void sibling_body_create(void) {
    const char *input = getenv("GOOSE_NATIVE_SIBLING_BODIES");
    if (!input) return;
    if (!sibling_peer) abort();
    const char *mode = getenv("GOOSE_NATIVE_SIBLING_BODY_MODE");
    sibling_body_install = mode && !strcmp(mode, "install");
    for (;;) {
        char *end;
        int64_t token = strtoll(input, &end, 10);
        if (input == end || token < 0 ||
            sibling_body_token_count >= sizeof sibling_body_tokens / sizeof *sibling_body_tokens)
            abort();
        sibling_body_tokens[sibling_body_token_count++] = token;
        if (!*end) break;
        if (*end != ',') abort();
        input = end + 1;
    }
    sibling_bodies = mmap(NULL, sizeof *sibling_bodies, PROT_READ | PROT_WRITE,
                          MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (sibling_bodies == MAP_FAILED) abort();
}

static PeerSlot *sibling_body_slot(int64_t route) {
    size_t i = route - PEER_SLOTS - 1;
    if (!sibling_bodies || i >= SIBLING_BODY_SLOTS) abort();
    return &sibling_bodies->slots[i].peer;
}

static void sibling_body_report(void) {
    if (!sibling_bodies) return;
    size_t count = __atomic_load_n(&sibling_bodies->count, __ATOMIC_ACQUIRE);
    for (size_t i = 0; i < count; ++i) {
        const SiblingBodySlot *entry = &sibling_bodies->slots[i];
        const PeerSlot *slot = &entry->peer;
        fprintf(stderr, "LIVE_KEYED_SIBLING_SLOT %zu %" PRId64 " %" PRId64 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRIu64 " %" PRIu64 " %" PRIu64
                " %" PRId64 "\n", i, entry->token, slot->producer, slot->worker,
                slot->result.reason, slot->result.count, slot->producer_start,
                slot->published, slot->requested, slot->applied);
        sem_destroy(&sibling_bodies->slots[i].peer.ready);
    }
    munmap(sibling_bodies, sizeof *sibling_bodies);
    sibling_bodies = NULL;
}

static bool sibling_same_key(const OwnerKey *a, const OwnerKey *b) {
    return a->valid && b->valid && a->count == b->count &&
           !memcmp(a->word, b->word, (size_t)a->count * sizeof *a->word);
}

static OwnerView sibling_owner_view(GRef p, GRef c) {
    return (OwnerView){owner_table(p, c, T_P_nodes), owner_table(p, c, T_P_types),
        owner_table(p, c, T_P_symbols), owner_table(p, c, T_C_specializations),
        owner_table(p, c, T_C_bindings), owner_table(p, c, T_C_operation_functions),
        owner_table(p, c, T_P_node_extra_direct), owner_table(p, c, T_P_node_extras)};
}

static OwnerKey sibling_body_key(const OwnerView *view, int64_t function, int64_t symbol) {
    OwnerKey key = {0};
    const int64_t first = view->specializations.len - 16;
    for (int64_t id = view->specializations.len - 1; id >= 0 && id >= first; --id) {
        const uint8_t *spec = owner_row(view->specializations, id, 56);
        if (cell64(spec, 8) != symbol) continue;
        int64_t original = cell64(spec, 0);
        if (original < 0 || original >= owned->base[O_NODES] ||
            cell64(owner_row(view->symbols, symbol, 112), 16) != function)
            break;
        key.valid = true;
        key_add(&key, original);
        int64_t at = cell64(spec, 16), count = cell64(spec, 24);
        for (int64_t i = 0; i < count && key.valid; ++i) {
            const uint8_t *binding = owner_row(view->bindings, at + i, 25);
            int64_t formal = cell64(binding, 0);
            if (formal < 0 || formal >= owned->base[O_NODES]) {
                key.valid = false;
                break;
            }
            key_add(&key, formal);
            type_identity(&key, view, owned->base, cell64(binding, 8), 0, false);
            key_add(&key, binding[24] != 0);
        }
        key_add(&key, INT64_MIN);
        break;
    }
    return key;
}

static OwnerKey sibling_signature(const OwnerView *view, const uint8_t *node) {
    int64_t type = cell32(node, 48);
    OwnerKey key = {.valid = type >= 0 && type < view->types.len};
    if (!key.valid) return key;
    const uint8_t *signature = owner_row(view->types, type, 173);
    int64_t result = cell64(signature, 8);
    key.valid = result >= -1 && result < view->types.len && cell64(signature, 0) == 10;
    if (!key.valid) return key;
    key_add(&key, cell64(signature, 40));
    type_identity(&key, view, owned->base, result, 0, false);
    size_t count = 0;
    for (int64_t FN = cell32(node, 24); FN >= 0 && key.valid;) {
        if (FN >= view->nodes.len || ++count > SIBLING_FORMALS) {
            key.valid = false;
            break;
        }
        const uint8_t *formal = owner_row(view->nodes, FN, 64);
        type_identity(&key, view, owned->base, cell32(formal, 48), 0, false);
        FN = cell32(formal, 32);
    }
    key_add(&key, INT64_MIN);
    return key;
}

static int64_t sibling_shape_limit(int64_t function, bool symbol) {
    if (function == sibling_shape_node)
        return (symbol ? sibling_shape_symbol : sibling_shape_node) + 1;
    return symbol ? gt_peer_limit() : gt_peer_node_limit();
}

static int64_t sibling_route(int64_t token, int64_t fn, GRef p, GRef c) {
    if (!sibling_bodies || !delta_child || sibling_peer_excluded ||
        fn < peer_exchange->node_limit || !owned || owned_side != WORKER)
        return gt_peer_enter(token, fn);
    bool selected = false;
    for (size_t i = 0; i < sibling_body_token_count; ++i)
        if (sibling_body_tokens[i] == token) selected = true;
    if (!selected) return 0;

    OwnerView view = sibling_owner_view(p, c);
    const uint8_t *node = owner_row(view.nodes, fn, 64);
    int64_t symbol = cell32(node, 52);
    if (symbol < 0 || symbol >= view.symbols.len) return 0;
    OwnerKey binding = sibling_body_key(&view, fn, symbol);
    OwnerKey signature = sibling_signature(&view, node);
    if (!binding.valid || !signature.valid) {
        fprintf(stderr, "LIVE_KEYED_SIBLING_UNKEYED %d %" PRId64 " %" PRId64 " %d %d\n",
                sibling_peer_consumer, token, fn, binding.valid, signature.valid);
        return 0;
    }
    size_t count = __atomic_load_n(&sibling_bodies->count, __ATOMIC_ACQUIRE);
    for (size_t i = 0; i < count; ++i) {
        SiblingBodySlot *entry = &sibling_bodies->slots[i];
        if (entry->token != token || !sibling_same_key(&entry->binding, &binding) ||
            !sibling_same_key(&entry->signature, &signature)) continue;
        if (!sibling_peer_consumer || entry->peer.requested) return 0;
        entry->peer.worker = fn;
        entry->peer.requested = delta_ns();
        return -(int64_t)(PEER_SLOTS + i + 1);
    }
    if (sibling_peer_consumer || count == SIBLING_BODY_SLOTS) return 0;
    SiblingBodySlot *entry = &sibling_bodies->slots[count];
    entry->binding = binding;
    entry->signature = signature;
    entry->token = token;
    entry->peer.producer = fn;
    entry->peer.producer_start = delta_ns();
    entry->peer.worker = -1;
    entry->peer.applied = -1;
    if (sem_init(&entry->peer.ready, 1, 0)) abort();
    __atomic_store_n(&sibling_bodies->count, count + 1, __ATOMIC_RELEASE);
    return PEER_SLOTS + count + 6;
}

static bool sibling_project_packet(int64_t route, int64_t *words, int64_t used) {
    const PeerSlot *slot = sibling_body_slot(route);
    OwnerView view = sibling_owner_view(sibling_install_p, sibling_install_c);
    const uint8_t *node = owner_row(view.nodes, slot->worker, 64);
    int64_t type = cell32(node, 48);
    const uint8_t *signature = owner_row(view.types, type, 173);
    int64_t result = cell64(signature, 8);
    if (used < 8 || words[0] != slot->producer || words[1] != cell32(node, 20) ||
        words[4] < 0 || words[4] > SIBLING_FORMALS || words[5] < 0 ||
        words[5] > PEER_MAX / 4 || used != 8 + words[4] + words[5] * 4 ||
        words[6] < 0 || words[7] != cell64(signature, 40)) return false;
    /* An unconstrained result only admits the language's void type.
       Explicit results already passed the structural key comparison. */
    if (result < 0 && words[6] != 0) return false;
    if (result >= 0 && words[6] < peer_exchange->type_limit &&
        result < peer_exchange->type_limit && result != words[6]) return false;
    words[0] = slot->worker;
    words[2] = type;
    if (result >= 0) words[6] = result;
    int64_t previous[SIBLING_FORMALS];
    int64_t formal = cell32(node, 24);
    for (int64_t i = 0; i < words[4]; ++i) {
        if (formal < 0 || formal >= view.nodes.len) return false;
        const uint8_t *row = owner_row(view.nodes, formal, 64);
        previous[i] = words[8 + i];
        words[8 + i] = cell32(row, 48);
        formal = cell32(row, 32);
    }
    if (formal >= 0) return false;
    for (int64_t i = 8 + words[4]; i < used; i += 4) {
        int64_t slot_index = words[i + 1];
        if (words[i] == 1) {
            if (slot_index < 0 || slot_index >= words[4] || words[i + 2] != previous[slot_index])
                return false;
            words[i + 2] = words[8 + slot_index];
        } else if (words[i] != 0 || slot_index < 0 || slot_index >= peer_exchange->symbol_limit ||
                   words[i + 2] >= peer_exchange->type_limit) return false;
    }
    return true;
}

static g_t1 sibling_install_result(int64_t base, GRef p, GRef c, int64_t fn, int64_t route) {
    if (route <= PEER_SLOTS) return g_fn144292(base, p, c, fn, route);
    const uint8_t *node = owner_row(owner_table(p, c, T_P_nodes), fn, 64);
    sibling_install_p = p;
    sibling_install_c = c;
    sibling_shape_node = fn;
    sibling_shape_symbol = cell32(node, 52);
    sibling_shape_types = owner_table(p, c, T_P_types).len;
    g_t1 ready = g_fn144292(base, p, c, fn, route);
    sibling_shape_node = sibling_shape_symbol = -1;
    sibling_shape_types = 0;
    sibling_install_p = sibling_install_c = 0;
    return ready;
}

static void sibling_publish_result(int64_t base, GRef p, GRef c, int64_t fn,
                                   int64_t diagnostics, int64_t warnings, int64_t route) {
    if (route > PEER_SLOTS) {
        const uint8_t *node = owner_row(owner_table(p, c, T_P_nodes), fn, 64);
        sibling_shape_node = fn;
        sibling_shape_symbol = cell32(node, 52);
    }
    g_fn144222(base, p, c, fn, diagnostics, warnings, route);
    sibling_shape_node = sibling_shape_symbol = -1;
}

static int64_t sibling_type_limit(void) {
    return sibling_shape_types;
}
