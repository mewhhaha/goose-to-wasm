/* The first worker and the initOpen worker publish independent summaries.
 * The CLI scratch continuation consumes whichever finished facts match. */
enum { CLI_LOAD, CLI_VALIDATE, CLI_SCHEMA, CLI_OPEN_COUNT };
static const struct {
    const char *name;
    int64_t function, original, token;
} cli_open_targets[CLI_OPEN_COUNT] = {
    [CLI_LOAD] = {"load", -1, 1012772, 1714556},
    [CLI_VALIDATE] = {"validate", 999478, -1, 1693317},
    [CLI_SCHEMA] = {"schema", -1, 900733, 1522617},
};
static CliReceipt *cli_open_packets[CLI_OPEN_COUNT];

static void cli_open_initopen(const CliReceipt *launch) {
    const char *selection = combined_first_getenv("GOOSE_CLI_INITOPEN_RECEIPT");
    if (!selection) return;
    for (size_t i = 0; i < CLI_OPEN_COUNT; ++i) {
        if (strcmp(selection, "all") && strcmp(selection, cli_open_targets[i].name)) continue;
        CliReceipt *packet = mmap(NULL, sizeof *packet, PROT_READ | PROT_WRITE,
                                  MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        if (packet == MAP_FAILED) continue;
        packet->symbol_limit = launch->symbol_limit;
        packet->type_limit = launch->type_limit;
        packet->node_limit = launch->node_limit;
        packet->token_limit = launch->token_limit;
        packet->diagnostics = launch->diagnostics;
        packet->warnings = launch->warnings;
        packet->function = cli_open_targets[i].function;
        packet->original = cli_open_targets[i].original;
        packet->token = cli_open_targets[i].token;
        cli_open_packets[i] = packet;
    }
}

static bool cli_same_key(const OwnerKey *a, const OwnerKey *b) {
    return a->valid && b->valid && a->count == b->count &&
           !memcmp(a->word, b->word, a->count * sizeof a->word[0]);
}

static OwnerKey cli_signature_key(GRef p, GRef c, const CliReceipt *packet, int64_t fn) {
    const OwnerView view = sibling_owner_view(p, c);
    OwnerKey key = {.valid = true};
    const uint8_t *node = owner_row(view.nodes, fn, 64);
    int64_t type = cell32(node, 48);
    if (type < 0 || type >= view.types.len) return (OwnerKey){0};
    const uint8_t *signature = owner_row(view.types, type, 173);
    int64_t result = cell64(signature, 8);
    if (cell64(signature, 0) != 10 || result < 0 || result >= view.types.len) return (OwnerKey){0};
    const int64_t limits[O_COUNT] = {
        [O_NODES] = packet->node_limit, [O_TYPES] = packet->type_limit, [O_SYMBOLS] = packet->symbol_limit,
    };
    const bool structural = structural_instance_keys;
    structural_instance_keys = true;
    key_add(&key, cell64(signature, 40));
    type_identity(&key, &view, limits, result, 0, false);
    for (int64_t at = cell32(node, 24); at >= 0 && key.valid;) {
        if (at >= view.nodes.len) { key.valid = false; break; }
        const uint8_t *formal = owner_row(view.nodes, at, 64);
        int64_t formal_type = cell32(formal, 48);
        if (formal_type < 0 || formal_type >= view.types.len) { key.valid = false; break; }
        key_add(&key, cell64(formal, 8));
        type_identity(&key, &view, limits, formal_type, 0, false);
        at = cell32(formal, 32);
    }
    structural_instance_keys = structural;
    return key;
}

static OwnerKey cli_binding_key(GRef p, GRef c, const CliReceipt *packet,
                                 int64_t requested, int64_t *fn) {
    const OwnerView view = sibling_owner_view(p, c);
    const uint8_t *selected = NULL;
    for (int64_t i = 0; i < view.specializations.len; ++i) {
        const uint8_t *spec = owner_row(view.specializations, i, 56);
        if (cell64(spec, 0) != packet->original) continue;
        const int64_t symbol = cell64(spec, 8);
        if (symbol < 0 || symbol >= view.symbols.len) return (OwnerKey){0};
        const int64_t node = cell64(owner_row(view.symbols, symbol, 112), 16);
        if (requested >= 0 && node != requested) continue;
        if (node < 0 || node >= view.nodes.len || selected) return (OwnerKey){0};
        selected = spec;
        *fn = node;
    }
    if (!selected) return (OwnerKey){0};
    const int64_t first = cell64(selected, 16), count = cell64(selected, 24);
    if (first < 0 || first > view.bindings.len || count < 0 || count > view.bindings.len - first)
        return (OwnerKey){0};
    const int64_t limits[O_COUNT] = {
        [O_NODES] = packet->node_limit, [O_TYPES] = packet->type_limit, [O_SYMBOLS] = packet->symbol_limit,
    };
    OwnerKey key = {.valid = true};
    key_add(&key, packet->original);
    key_add(&key, count);
    const bool structural = structural_instance_keys;
    structural_instance_keys = true;
    for (int64_t i = 0; i < count && key.valid; ++i) {
        const uint8_t *row = owner_row(view.bindings, first + i, 25);
        int64_t parameter = cell64(row, 0), type = cell64(row, 8);
        if (parameter < 0 || parameter >= packet->node_limit || type < 0 || type >= view.types.len) {
            key.valid = false;
            break;
        }
        key_add(&key, parameter);
        key_add(&key, row[24] != 0);
        type_identity(&key, &view, limits, type, 0, false);
    }
    structural_instance_keys = structural;
    return key;
}

/* Catalog routes. */
static void cli_publish_initopen(GRef p, GRef c) {
    for (size_t i = 0; i < CLI_OPEN_COUNT; ++i) {
        CliReceipt *packet = cli_open_packets[i];
        if (!packet) continue;
        int reason = 0;
        if (packet->original >= 0) {
            packet->binding_key = cli_binding_key(p, c, packet, -1, &packet->function);
            if (!packet->binding_key.valid) reason = 9;
        }
        if (!reason) reason = cli_capture(p, c, packet);
        __atomic_store_n(&packet->status, reason ? -reason : 1, __ATOMIC_RELEASE);
        fprintf(stderr, "LIVE_INITOPEN_RECEIPT_SEND %s %d %" PRId64 " %" PRId64 " %" PRId64 "\n",
                cli_open_targets[i].name, reason, packet->function, packet->effects, packet->returns);
    }
}

static bool cli_receipt_install(int64_t base, GRef p, GRef c, int64_t fn) {
    if (!cli_receipt || !first_cli_speculating || fn < 0) return false;
    if (fn == CLI_COMPILE_STAGED) {
        int reason = cli_apply(base, p, c, fn, cli_receipt);
        fprintf(stderr, "LIVE_CLI_RECEIPT_APPLY %d\n", reason);
        return reason == 0;
    }
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    if (fn >= nodes.len) return false;
    const uint8_t *node = first_owner_row(nodes, fn, 64);
    if (first_cell64(node, 8) & cli_checked) return false;
    const int64_t token = first_cell32(node, 20);
    for (size_t i = 0; i < CLI_OPEN_COUNT; ++i) {
        const CliReceipt *packet = cli_open_packets[i];
        if (!packet || token != packet->token) continue;
        int reason = 1;
        if (__atomic_load_n(&packet->status, __ATOMIC_ACQUIRE) == 1) {
            reason = 9;
            int64_t owned = fn;
            if (packet->original >= 0) {
                const OwnerKey key = cli_binding_key(p, c, packet, fn, &owned);
                if (cli_same_key(&key, &packet->binding_key))
                    reason = cli_apply(base, p, c, owned, packet);
            } else if (fn == packet->function) reason = cli_apply(base, p, c, fn, packet);
        }
        fprintf(stderr, "LIVE_INITOPEN_RECEIPT_APPLY %s %d %" PRId64 "\n",
                cli_open_targets[i].name, reason, fn);
        return reason == 0;
    }
    return false;
}
