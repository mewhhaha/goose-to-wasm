/* Resolve independently checked lexical declarations anchored to the same
   original node, with a validated path to the same containing scope. */
typedef struct { int64_t worker, prior; } DeclarationScopePair;

static bool known_id_equal(int domain, int64_t worker, int64_t prior) {
    return live_predecessor_id(&native_maps[domain], &worker) && worker == prior;
}

static bool lexical_scope_path(LiveAppends scopes, OwnerRows ordered, bool *used,
                               int64_t worker, int64_t prior,
                               DeclarationScopePair *path, size_t *count) {
    const OwnedMap *map = &native_maps[O_SCOPES];
    for (;;) {
        if (known_id_equal(O_SCOPES, worker, prior)) break;
        if (worker < map->first || worker >= map->wlen ||
            prior < map->first || prior >= map->plen ||
            map->alias[worker - map->first] >= 0 || used[prior - map->first] ||
            *count == 64)
            return false;
        const uint8_t *a = live_append(scopes, worker);
        const uint8_t *b = owner_row(ordered, prior, ordered.width);
        if (!known_id_equal(O_NODES, cell64(a, 8), cell64(b, 8)) ||
            cell64(a, 16) != cell64(b, 16) ||
            !known_id_equal(O_NODES, cell64(a, 24), cell64(b, 24)))
            return false;
        path[(*count)++] = (DeclarationScopePair){worker, prior};
        int64_t parent_a = cell64(a, 0), parent_b = cell64(b, 0);
        if (parent_a >= worker || parent_b >= prior) return false;
        worker = parent_a;
        prior = parent_b;
    }
    for (size_t i = 0; i < *count; i++) {
        const uint8_t *a = live_append(scopes, path[i].worker);
        const uint8_t *b = owner_row(ordered, path[i].prior, ordered.width);
        int64_t root_a = cell64(a, 32), root_b = cell64(b, 32);
        bool matched = known_id_equal(O_SCOPES, root_a, root_b);
        for (size_t j = i; !matched && j < *count; j++)
            matched = path[j].worker == root_a && path[j].prior == root_b;
        if (!matched) return false;
    }
    return true;
}

static bool same_declaration(const uint8_t *worker, const uint8_t *prior, uint32_t node) {
    // Name token, type, attached declaration, slot, flags and lexical owner.
    if (!known_id_equal(O_TOKENS, cell64(worker, 0), cell64(prior, 0)) ||
        !known_id_equal(O_TYPES, cell64(worker, 8), cell64(prior, 8)) ||
        cell64(worker, 16) != node || cell64(prior, 16) != node ||
        memcmp(worker + 32, prior + 32, 16) ||
        !known_id_equal(O_NODES, cell64(worker, 56), cell64(prior, 56)) ||
        memcmp(worker + 64, prior + 64, 16))
        return false;
    // These local declarations carry no provenance or named component.
    return cell64(worker, 80) < 0 && cell64(prior, 80) < 0 &&
        cell64(worker, 96) < 0 && cell64(prior, 96) < 0 &&
        cell64(worker, 104) < 0 && cell64(prior, 104) < 0;
}

static void live_declaration_aliases(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_DECLARATION_ALIASES")) return;
    OwnedMap *sym = &native_maps[O_SYMBOLS], *scope = &native_maps[O_SCOPES];
    bool *used_syms = live_prior_usage(sym), *used_scopes = live_prior_usage(scope);
    const SparseDiff *delta = &native_shared->tables[T_P_nodes];
    const uint8_t *data = native_shared->data + delta->mutations;
    const uint8_t *end = native_shared->data + delta->appended;
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    OwnerRows symbols = owner_table(p, c, T_P_symbols);
    OwnerRows scopes = owner_table(p, c, T_C_scopes);
    LiveAppends worker_symbols = live_appends(T_P_symbols);
    LiveAppends worker_scopes = live_appends(T_C_scopes);
    size_t bindings = 0, lexical = 0;
    for (int64_t i = 0; i < delta->count; i++) {
        SPARSE_REQUIRE(end - data >= 6);
        uint32_t node;
        uint16_t mask;
        memcpy(&node, data, 4);
        memcpy(&mask, data + 4, 2);
        data += 6;
        const uint8_t *prior_node = owner_row(nodes, node, 64);
        int32_t kind = cell32(prior_node, 16), token = cell32(prior_node, 20);
        int32_t local = -1;
        unsigned bits = mask & ((1U << LF_COUNT) - 1);
        while (bits) {
            unsigned field = (unsigned)__builtin_ctz(bits);
            bits &= bits - 1;
            size_t width = field < 2 ? 8 : 4;
            SPARSE_REQUIRE((size_t)(end - data) >= 2 * width + (field == LF_AUX));
            if (field == LF_KIND) kind = cell32(data, 4);
            if (field == LF_TOKEN) token = cell32(data, 4);
            if (field == LF_SYMBOL) local = cell32(data, 4);
            data += 2 * width + (field == LF_AUX);
        }
        int32_t canonical = cell32(prior_node, 52);
        if ((kind != 10 && kind != 4) || kind != cell32(prior_node, 16) ||
            !known_id_equal(O_TOKENS, token, cell32(prior_node, 20)) ||
            (mask & LF_NODE_SYMBOL) || local < sym->first || local >= sym->wlen ||
            canonical < sym->first || canonical >= sym->plen ||
            sym->alias[local - sym->first] >= 0 || used_syms[canonical - sym->first])
            continue;

        const uint8_t *w = live_append(worker_symbols, local);
        const uint8_t *o = owner_row(symbols, canonical, 112);
        if (!same_declaration(w, o, node)) continue;
        DeclarationScopePair path[64];
        size_t count = 0;
        if (!lexical_scope_path(worker_scopes, scopes, used_scopes, cell64(w, 24), cell64(o, 24),
                                path, &count))
            continue;
        while (count) {
            DeclarationScopePair pair = path[--count];
            lexical += live_alias(scope, used_scopes, pair.worker, pair.prior);
        }
        bindings += live_alias(sym, used_syms, local, canonical);
    }
    SPARSE_REQUIRE(data == end);
    free(used_syms);
    free(used_scopes);
    fprintf(stderr, "LIVE_DECLARATION_ALIASES %zu %zu\n", bindings, lexical);
}
