/* Keep the common allocator prefix and log the first check after each
 * specialization registration. The constructor and callee entry can run
 * in different call frames, so record both the caller and the target. */
static bool lower_ledger_enabled;
static int64_t lower_ledger_prefix[O_COUNT];
static int64_t lower_ledger_next = -1;

static bool lower_ledger_boundary(int64_t function) {
    if (!lower_ledger_enabled || lower_child) return false;
    return function == EFFECT_HEADERS || function == 226773 || function == 287840 ||
           function == 299363 || function == 294074 || function == 261589 ||
           function == 297691 || function == COLLECT_HEADERS || function == VALIDATE_BODIES;
}

static void lower_ledger_begin(GRef p, GRef c) {
    if (lower_ledger_next >= 0) return;
    owner_lengths(p, c, lower_ledger_prefix);
    lower_ledger_next = lower_ledger_prefix[O_SPECS];
    fprintf(stderr, "LOWER_LEDGER_START %" PRId64 " %" PRId64 " %" PRId64 " %" PRIu64 "\n",
            lower_ledger_prefix[O_NODES], lower_ledger_prefix[O_TYPES], lower_ledger_next, delta_ns());
}

static void lower_ledger_enter(GRef p, GRef c) {
    if (lower_ledger_next < 0 || (!lower_child && (first_delta_child || delta_child))) return;
    const OwnerRows specs = owner_table(p, c, T_C_specializations);
    if (specs.len <= lower_ledger_next) return;
    const OwnerView view = sibling_owner_view(p, c);
    const int64_t producer = ((const DeltaChecker *)g_address(c))->C_function_node;
    const uint64_t now = delta_ns();
    const bool saved = structural_instance_keys;
    structural_instance_keys = true;
    for (int64_t slot = lower_ledger_next; slot < specs.len; ++slot) {
        const uint8_t *spec = owner_row(specs, slot, 56);
        const int64_t original = cell64(spec, 0), symbol = cell64(spec, 8);
        const int64_t first = cell64(spec, 16), count = cell64(spec, 24);
        if (original < 0 || original >= view.nodes.len || symbol < 0 || symbol >= view.symbols.len) continue;
        const int64_t token = cell32(owner_row(view.nodes, original, 64), 20);
        const int64_t target = cell64(owner_row(view.symbols, symbol, 112), 16);
        OwnerKey key = {.valid = original < lower_ledger_prefix[O_NODES] &&
            first >= 0 && count >= 0 && first <= view.bindings.len && count <= view.bindings.len - first};
        for (int64_t i = 0; i < count && key.valid; ++i) {
            const uint8_t *binding = owner_row(view.bindings, first + i, 25);
            const int64_t site = cell64(binding, 0), type = cell64(binding, 8);
            key.valid = site >= 0 && site < lower_ledger_prefix[O_NODES] && type >= 0 && type < view.types.len;
            key_add(&key, site);
            type_identity(&key, &view, lower_ledger_prefix, type, 0, false);
            key_add(&key, binding[24] != 0);
            key_add(&key, INT64_MIN);
        }
        char line[4096];
        int at = snprintf(line, sizeof line, "LOWER_SPEC %c %" PRId64 " %" PRIu64
                " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %d %d",
                lower_child ? 'W' : 'P', slot, now, producer, target, original, token, count,
                key.valid, key.valid ? key.count : 0);
        SPARSE_REQUIRE(at > 0 && (size_t)at < sizeof line);
        if (key.valid) for (size_t i = 0; i < key.count; ++i) {
            int n = snprintf(line + at, sizeof line - (size_t)at, " %016" PRIx64, (uint64_t)key.word[i]);
            SPARSE_REQUIRE(n > 0 && (size_t)n < sizeof line - (size_t)at);
            at += n;
        }
        line[at++] = '\n';
        SPARSE_REQUIRE(write(STDERR_FILENO, line, (size_t)at) == at);
    }
    structural_instance_keys = saved;
    lower_ledger_next = specs.len;
}

static void lower_ledger_return(GRef p, GRef c, int64_t function) {
    if (lower_ledger_next < 0) return;
    lower_ledger_enter(p, c);
    if (lower_ledger_boundary(function) || function == LOWER)
        fprintf(stderr, "LOWER_CUT %c %" PRId64 " %" PRIu64 " %" PRId64 "\n",
                lower_child ? 'W' : 'P', function, delta_ns(), lower_ledger_next);
}
