/* Share a finished non-generic callee's checking facts. Only the optional
 * continuation reads them. Its checked nodes never enter an output packet. */
enum { CLI_COMPILE_STAGED = 660704, CLI_FUNCTION_TOKEN = 1130968,
       CLI_FACT_LIMIT = 1024, CLI_FORMAL_LIMIT = 16, CLI_TYPE_WIDTH = 173, CLI_OWNER_BINDINGS = 8 };
enum { CLI_ROOT_GLOBAL, CLI_ROOT_FORMAL, CLI_ROOT_SENTINEL, CLI_ROOT_DECLARATION, CLI_ROOT_OWNER };
static const int64_t cli_checked = INT64_C(256);
static const int64_t cli_can_change = INT64_C(256) | INT64_C(8192) |
    INT64_C(68719476736) | INT64_C(137438953472);

typedef struct {
    int64_t parameter, value;
    bool literal;
} CliBinding;

typedef struct {
    int64_t tag, id, type, name, decl, owner, flags, slot;
    int64_t source, owner_template, binding_count;
    CliBinding bindings[CLI_OWNER_BINDINGS];
} CliRoot;

typedef struct {
    CliRoot root;
    int64_t kind, field;
} CliFact;

typedef struct {
    int status;
    int64_t symbol_limit, type_limit, node_limit, token_limit, diagnostics, warnings;
    int64_t flags, type, result, formal_count, effects, returns;
    int64_t formal_types[CLI_FORMAL_LIMIT];
    uint8_t signature[CLI_TYPE_WIDTH], result_type[CLI_TYPE_WIDTH];
    CliFact facts[CLI_FACT_LIMIT];
} CliReceipt;

static CliReceipt *cli_receipt;

static void cli_receipt_open(GRef p, GRef c) {
    void *box = mmap(NULL, sizeof *cli_receipt, PROT_READ | PROT_WRITE,
                     MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (box == MAP_FAILED) return;
    cli_receipt = box;
    cli_receipt->symbol_limit = first_owner_table(p, c, T_P_symbols).len;
    cli_receipt->type_limit = first_owner_table(p, c, T_P_types).len;
    cli_receipt->node_limit = first_owner_table(p, c, T_P_nodes).len;
    cli_receipt->token_limit = first_owner_table(p, c, 3).len;
    cli_receipt->diagnostics = first_owner_table(p, c, T_P_diagnostics).len;
    cli_receipt->warnings = first_owner_table(p, c, T_P_warnings).len;
}

static int64_t cli_fact_head(GRef p, GRef c, int table) {
    first_OwnerRows lists = first_owner_table(p, c, table);
    return CLI_COMPILE_STAGED < lists.len ?
        first_cell64(first_owner_row(lists, CLI_COMPILE_STAGED, 20), 0) : -1;
}

static bool cli_receipt_local_state(GRef p, GRef c) {
    first_OwnerRows env = first_owner_table(p, c, T_C_environment_heads);
    if (CLI_COMPILE_STAGED < env.len &&
        first_cell64(first_owner_row(env, CLI_COMPILE_STAGED, 8), 0) >= 0) return false;
    first_OwnerRows needs = first_owner_table(p, c, T_C_needs);
    for (int64_t i = 0; i < needs.len; ++i)
        if (first_cell64(first_owner_row(needs, i, 16), 0) == CLI_COMPILE_STAGED) return false;
    return true;
}

static bool cli_pack_owner(GRef p, GRef c, CliRoot *root) {
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    if (root->decl < 0 || root->decl >= nodes.len ||
        root->owner < 0 || root->owner >= nodes.len ||
        root->name < 0 || root->name >= cli_receipt->token_limit) return false;
    root->source = first_cell32(first_owner_row(nodes, root->decl, 64), 20);
    const uint8_t *owner = first_owner_row(nodes, root->owner, 64);
    const int64_t symbol = first_cell32(owner, 52);
    const int64_t site = first_cell32(owner, 20);
    if (root->source < 0 || root->source >= cli_receipt->token_limit || !(first_cell64(owner, 8) & cli_checked))
        return false;
    first_OwnerRows specs = first_owner_table(p, c, T_C_specializations);
    first_OwnerRows bindings = first_owner_table(p, c, T_C_bindings);
    for (int64_t i = 0; i < specs.len; ++i) {
        const uint8_t *spec = first_owner_row(specs, i, 56);
        if (first_cell64(spec, 8) != symbol) continue;
        root->owner_template = first_cell64(spec, 0);
        root->binding_count = first_cell64(spec, 24);
        fprintf(stderr, "LIVE_CLI_RECEIPT_OWNER %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                root->owner, site, root->owner_template, root->binding_count);
        if (root->owner_template < 0 || root->owner_template >= cli_receipt->node_limit ||
            root->binding_count < 0 || root->binding_count > CLI_OWNER_BINDINGS) return false;
        int64_t first = first_cell64(spec, 16);
        if (first < 0 || root->binding_count > bindings.len - first) return false;
        for (int64_t j = 0; j < root->binding_count; ++j) {
            const uint8_t *row = first_owner_row(bindings, first + j, 25);
            CliBinding binding = {first_cell64(row, 0), first_cell64(row, 8), row[24] != 0};
            if (binding.parameter < 0 || binding.parameter >= cli_receipt->node_limit ||
                binding.value < 0 || binding.value >= cli_receipt->type_limit) return false;
            root->bindings[j] = binding;
        }
        root->tag = CLI_ROOT_OWNER;
        return true;
    }
    fprintf(stderr, "LIVE_CLI_RECEIPT_OWNER %" PRId64 " %" PRId64 " -1 -1\n", root->owner, site);
    return false;
}

static bool cli_pack_root(GRef p, GRef c, first_OwnerRows symbols, int64_t root, CliRoot *out) {
    if (root < 0 || root >= symbols.len) return false;
    const uint8_t *s = first_owner_row(symbols, root, 112);
    *out = (CliRoot){.id = root, .type = first_cell64(s, 8), .name = first_cell64(s, 0),
                     .decl = first_cell64(s, 16), .flags = first_cell64(s, 40),
                     .owner = first_cell64(s, 56), .slot = first_cell64(s, 32)};
    if (out->type < 0 || out->type >= cli_receipt->type_limit) return false;
    if ((out->flags & 4) && out->owner == CLI_COMPILE_STAGED) {
        out->tag = CLI_ROOT_FORMAL;
        out->id = out->slot;
        return out->id >= 0 && out->id < cli_receipt->formal_count;
    }
    if ((out->flags & 2) && root < cli_receipt->symbol_limit) return true;
    if (combined_first_getenv("GOOSE_CLI_DECLARED_ROOTS") &&
        out->name >= 0 && out->name < cli_receipt->token_limit &&
        out->owner >= -1 && out->owner < cli_receipt->node_limit &&
        out->decl >= 0 && out->decl < cli_receipt->node_limit) {
        out->tag = CLI_ROOT_DECLARATION;
        return true;
    }
    return combined_first_getenv("GOOSE_CLI_OWNER_ROOTS") && cli_pack_owner(p, c, out);
}

static int cli_capture_compile(GRef p, GRef c) {
    CliReceipt *packet = cli_receipt;
    if (first_owner_table(p, c, T_P_diagnostics).len != packet->diagnostics ||
        first_owner_table(p, c, T_P_warnings).len != packet->warnings) return 1;
    if (!cli_receipt_local_state(p, c)) return 2;
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    first_OwnerRows types = first_owner_table(p, c, T_P_types);
    first_OwnerRows symbols = first_owner_table(p, c, T_P_symbols);
    const uint8_t *decl = first_owner_row(nodes, CLI_COMPILE_STAGED, 64);
    packet->flags = first_cell64(decl, 8);
    packet->type = first_cell32(decl, 48);
    if (!(packet->flags & cli_checked) || (packet->flags & (4096 | 4194304)) ||
        first_cell32(decl, 20) != CLI_FUNCTION_TOKEN || packet->type < 0 ||
        packet->type >= packet->type_limit) return 3;
    const uint8_t *signature = first_owner_row(types, packet->type, CLI_TYPE_WIDTH);
    packet->result = first_cell64(signature, 8);
    if (first_cell64(signature, 0) != 10 || packet->result < 0 ||
        packet->result >= packet->type_limit) return 4;
    memcpy(packet->signature, signature, CLI_TYPE_WIDTH);
    memcpy(packet->result_type, first_owner_row(types, packet->result, CLI_TYPE_WIDTH), CLI_TYPE_WIDTH);
    for (int64_t at = first_cell32(decl, 24); at >= 0;) {
        if (at >= nodes.len || packet->formal_count == CLI_FORMAL_LIMIT) return 5;
        const uint8_t *formal = first_owner_row(nodes, at, 64);
        packet->formal_types[packet->formal_count++] = first_cell32(formal, 48);
        at = first_cell32(formal, 32);
    }
    first_OwnerRows effects = first_owner_table(p, c, T_C_effects);
    for (int64_t at = cli_fact_head(p, c, T_C_effect_lists); at >= 0;) {
        if (at >= effects.len || packet->effects == CLI_FACT_LIMIT) return 6;
        const uint8_t *row = first_owner_row(effects, at, 32);
        CliFact *fact = &packet->facts[packet->effects];
        fact->kind = first_cell64(row, 16);
        if (fact->kind < 0 || fact->kind > 7 || !cli_pack_root(p, c, symbols, first_cell64(row, 8), &fact->root)) {
            fprintf(stderr, "LIVE_CLI_RECEIPT_ROOT %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                    first_cell64(row, 8), fact->kind, packet->effects, fact->root.type,
                    fact->root.name, fact->root.decl, fact->root.owner, fact->root.flags,
                    fact->root.slot, packet->symbol_limit, packet->type_limit, packet->node_limit);
            return 7;
        }
        ++packet->effects;
        int64_t next = first_cell64(row, 24);
        if (next >= 0 && next <= at) return 6;
        at = next;
    }
    first_OwnerRows returns = first_owner_table(p, c, T_C_return_roots);
    for (int64_t at = cli_fact_head(p, c, T_C_return_root_lists); at >= 0;) {
        if (at >= returns.len || packet->effects + packet->returns == CLI_FACT_LIMIT) return 8;
        const uint8_t *row = first_owner_row(returns, at, 40);
        CliFact *fact = &packet->facts[packet->effects + packet->returns];
        fact->field = first_cell64(row, 8);
        fact->kind = first_cell64(row, 24);
        const int64_t root = first_cell64(row, 16);
        if (fact->field < 0 || fact->kind < 0 || fact->kind > 7 || root < -2 ||
            (root >= 0 && !cli_pack_root(p, c, symbols, root, &fact->root))) return 8;
        if (root < 0) fact->root = (CliRoot){.tag = CLI_ROOT_SENTINEL, .id = root};
        ++packet->returns;
        int64_t next = first_cell64(row, 32);
        if (next >= 0 && next <= at) return 8;
        at = next;
    }
    return 0;
}

static void cli_receipt_publish(GRef p, GRef c) {
    int reason = cli_capture_compile(p, c);
    __atomic_store_n(&cli_receipt->status, reason ? -reason : 1, __ATOMIC_RELEASE);
    fprintf(stderr, "LIVE_CLI_RECEIPT_SEND %d %" PRId64 " %" PRId64 "\n",
            reason, cli_receipt->effects, cli_receipt->returns);
}

static bool cli_root_matches(const uint8_t *s, const CliRoot *root) {
    return first_cell64(s, 8) == root->type && first_cell64(s, 0) == root->name &&
           first_cell64(s, 16) == root->decl && first_cell64(s, 56) == root->owner &&
           first_cell64(s, 40) == root->flags && first_cell64(s, 32) == root->slot;
}

static int64_t cli_resolve_owner(GRef p, GRef c, first_OwnerRows symbols, const CliRoot *root) {
    first_OwnerRows specs = first_owner_table(p, c, T_C_specializations);
    first_OwnerRows bindings = first_owner_table(p, c, T_C_bindings);
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    int64_t owner = -1;
    for (int64_t i = 0; i < specs.len; ++i) {
        const uint8_t *spec = first_owner_row(specs, i, 56);
        if (first_cell64(spec, 0) != root->owner_template ||
            first_cell64(spec, 24) != root->binding_count) continue;
        const int64_t first = first_cell64(spec, 16);
        if (first < 0 || root->binding_count > bindings.len - first) return -3;
        bool matches = true;
        for (int64_t j = 0; j < root->binding_count; ++j) {
            const uint8_t *row = first_owner_row(bindings, first + j, 25);
            const CliBinding *key = &root->bindings[j];
            if (first_cell64(row, 0) != key->parameter || first_cell64(row, 8) != key->value ||
                (row[24] != 0) != key->literal) { matches = false; break; }
        }
        if (!matches) continue;
        int64_t symbol = first_cell64(spec, 8);
        if (owner >= 0 || symbol < 0 || symbol >= symbols.len) return -3;
        owner = first_cell64(first_owner_row(symbols, symbol, 112), 16);
        if (owner < 0 || owner >= nodes.len ||
            !(first_cell64(first_owner_row(nodes, owner, 64), 8) & cli_checked)) return -3;
    }
    if (owner < 0) return -3;
    int64_t match = -3;
    for (int64_t i = 0; i < symbols.len; ++i) {
        const uint8_t *s = first_owner_row(symbols, i, 112);
        if (first_cell64(s, 56) != owner || first_cell64(s, 8) != root->type ||
            first_cell64(s, 0) != root->name || first_cell64(s, 40) != root->flags ||
            first_cell64(s, 32) != root->slot) continue;
        const int64_t decl = first_cell64(s, 16);
        if (decl < 0 || decl >= nodes.len || first_cell32(first_owner_row(nodes, decl, 64), 20) != root->source)
            continue;
        if (match >= 0) return -3;
        match = i;
    }
    return match;
}

static int64_t cli_resolve_root(GRef p, GRef c, first_OwnerRows symbols, const CliRoot *root,
                                const int64_t *formals, int64_t count) {
    if (root->tag == CLI_ROOT_SENTINEL) return root->id;
    if (root->tag == CLI_ROOT_OWNER) return cli_resolve_owner(p, c, symbols, root);
    if (root->tag == CLI_ROOT_DECLARATION) {
        int64_t match = -3;
        for (int64_t i = 0; i < symbols.len; ++i) {
            if (!cli_root_matches(first_owner_row(symbols, i, 112), root)) continue;
            if (match >= 0) return -3;
            match = i;
        }
        return match;
    }
    int64_t id = root->id;
    if (root->tag == CLI_ROOT_FORMAL) {
        if (id < 0 || id >= count) return -3;
        id = formals[id];
    }
    if (id < 0 || id >= symbols.len) return -3;
    if (!cli_root_matches(first_owner_row(symbols, id, 112), root)) return -3;
    return id;
}

static int cli_apply_compile(int64_t base, GRef p, GRef c) {
    const CliReceipt *packet = cli_receipt;
    if (__atomic_load_n(&packet->status, __ATOMIC_ACQUIRE) != 1) return 1;
    if (!cli_receipt_local_state(p, c) || cli_fact_head(p, c, T_C_effect_lists) >= 0 ||
        cli_fact_head(p, c, T_C_return_root_lists) >= 0) return 2;
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    first_OwnerRows types = first_owner_table(p, c, T_P_types);
    first_OwnerRows symbols = first_owner_table(p, c, T_P_symbols);
    uint8_t *decl = (uint8_t *)first_owner_row(nodes, CLI_COMPILE_STAGED, 64);
    const int64_t flags = first_cell64(decl, 8), type = first_cell32(decl, 48);
    if ((flags & cli_checked) || ((flags ^ packet->flags) & ~cli_can_change) ||
        type != packet->type || type >= types.len || first_cell32(decl, 20) != CLI_FUNCTION_TOKEN)
        return 3;
    if (packet->result >= types.len ||
        memcmp(packet->signature, first_owner_row(types, type, CLI_TYPE_WIDTH), CLI_TYPE_WIDTH) ||
        memcmp(packet->result_type, first_owner_row(types, packet->result, CLI_TYPE_WIDTH), CLI_TYPE_WIDTH))
        return 4;
    int64_t formals[CLI_FORMAL_LIMIT], count = 0;
    for (int64_t at = first_cell32(decl, 24); at >= 0;) {
        if (at >= nodes.len || count == packet->formal_count) return 5;
        const uint8_t *formal = first_owner_row(nodes, at, 64);
        if (first_cell32(formal, 48) != packet->formal_types[count]) return 5;
        formals[count++] = first_cell32(formal, 52);
        at = first_cell32(formal, 32);
    }
    if (count != packet->formal_count) return 5;
    int64_t roots[CLI_FACT_LIMIT];
    for (int64_t i = 0; i < packet->effects + packet->returns; ++i) {
        roots[i] = cli_resolve_root(p, c, symbols, &packet->facts[i].root, formals, count);
        if (roots[i] < (i < packet->effects ? 0 : -2)) return 6;
    }
    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    const int64_t caller = checker->C_function_node;
    checker->C_function_node = CLI_COMPILE_STAGED;
    for (int64_t i = 0; i < packet->effects; ++i)
        g_fn54486(base + 2, p, c, roots[i], packet->facts[i].kind);
    checker->C_function_node = caller;
    for (int64_t i = packet->effects; i < packet->effects + packet->returns; ++i) {
        g_t163 row = {CLI_COMPILE_STAGED, packet->facts[i].field, roots[i], packet->facts[i].kind, -1};
        g_fn103193(base + 2, c, row);
    }
    first_live_set_word(decl, 8, packet->flags);
    return 0;
}

static bool cli_receipt_install(int64_t base, GRef p, GRef c, int64_t fn) {
    if (!cli_receipt || !first_cli_speculating || fn != CLI_COMPILE_STAGED) return false;
    int reason = cli_apply_compile(base, p, c);
    fprintf(stderr, "LIVE_CLI_RECEIPT_APPLY %d\n", reason);
    return reason == 0;
}
