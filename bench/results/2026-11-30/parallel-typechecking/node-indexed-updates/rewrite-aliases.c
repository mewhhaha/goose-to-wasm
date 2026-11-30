/* Pair a fully identified child of the same original syntax row. */
static bool same_rewrite(const uint8_t *worker, const uint8_t *prior, uint8_t tags) {
    int64_t integer = cell64(worker, 0);
    if ((tags & TAG_QUALIFIER) &&
        !live_predecessor_id(&native_maps[O_TOKENS], &integer))
        return false;
    if (integer != cell64(prior, 0) || cell64(worker, 8) != cell64(prior, 8) ||
        cell32(worker, 16) != cell32(prior, 16) ||
        !known_id_equal(O_TOKENS, cell32(worker, 20), cell32(prior, 20)) ||
        !known_id_equal(O_TYPES, cell32(worker, 48), cell32(prior, 48)) ||
        !known_id_equal(tags & TAG_NODE_SYMBOL ? O_NODES : O_SYMBOLS,
                        cell32(worker, 52), cell32(prior, 52)) ||
        !known_id_equal(tags & TAG_TYPE_AUX ? O_TYPES : O_NODES,
                        cell32(worker, 60), cell32(prior, 60)))
        return false;
    for (size_t at = 24; at <= 44; at += 4)
        if (!known_id_equal(O_NODES, cell32(worker, at), cell32(prior, at)))
            return false;
    return true;
}

static void live_rewrite_aliases(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_REWRITE_ALIASES")) return;
    OwnedMap *node_map = &native_maps[O_NODES], *scope_map = &native_maps[O_SCOPES];
    bool *nodes_used = live_prior_usage(node_map), *scopes_used = live_prior_usage(scope_map);
    const SparseDiff *delta = &native_shared->tables[T_P_nodes];
    OwnerRows nodes = owner_table(p, c, T_P_nodes), scopes = owner_table(p, c, T_C_scopes);
    LiveAppends worker = live_appends(T_P_nodes), worker_scopes = live_appends(T_C_scopes);
    const uint8_t *tags = native_shared->data + native_shared->node_tags;
    const uint8_t *end = native_shared->data + delta->appended;
    size_t paired = 0, lexical = 0;
    for (int pass = 0; pass < 2; pass++) {
        size_t initial_count = paired;
        const uint8_t *data = native_shared->data + delta->mutations;
        for (int64_t i = 0; i < delta->count; i++) {
            SPARSE_REQUIRE(end - data >= 6);
            uint32_t node;
            uint16_t mask;
            memcpy(&node, data, 4);
            memcpy(&mask, data + 4, 2);
            data += 6;
            const uint8_t *anchor = owner_row(nodes, node, 64);
            int32_t kind = cell32(anchor, 16), token = cell32(anchor, 20);
            unsigned bits = mask & ((1U << LF_COUNT) - 1);
            while (bits) {
                unsigned f = (unsigned)__builtin_ctz(bits);
                bits &= bits - 1;
                size_t width = f < 2 ? 8 : 4;
                SPARSE_REQUIRE((size_t)(end - data) >= 2 * width + (f == LF_AUX));
                if (f == LF_KIND) kind = cell32(data, 4);
                if (f == LF_TOKEN) token = cell32(data, 4);
                const uint8_t *pair = data;
                data += 2 * width + (f == LF_AUX);
                if (f < LF_FIRST || f > LF_THIRD || kind != cell32(anchor, 16) ||
                    !known_id_equal(O_TOKENS, token, cell32(anchor, 20)))
                    continue;
                int32_t base = cell32(pair, 0), local = cell32(pair, 4);
                int32_t canonical = cell32(anchor, 24 + 4 * (f - LF_FIRST));
                if (local < node_map->first || local >= node_map->wlen ||
                    canonical < node_map->first || canonical >= node_map->plen ||
                    node_map->alias[local - node_map->first] >= 0 ||
                    nodes_used[canonical - node_map->first] || canonical == base)
                    continue;
                const uint8_t *w = live_append(worker, local);
                const uint8_t *o = owner_row(nodes, canonical, 64);
                if (!same_rewrite(w, o, tags[local - worker.first])) continue;
                DeclarationScopePair scopes_path[64];
                size_t count = 0;
                if (!lexical_scope_path(worker_scopes, scopes, scopes_used,
                                        cell32(w, 56), cell32(o, 56), scopes_path, &count))
                    continue;
                while (count) {
                    DeclarationScopePair pair_scope = scopes_path[--count];
                    lexical += live_alias(scope_map, scopes_used, pair_scope.worker, pair_scope.prior);
                }
                paired += live_alias(node_map, nodes_used, local, canonical);
            }
        }
        SPARSE_REQUIRE(data == end);
        if (paired == initial_count) break;
    }
    free(nodes_used);
    free(scopes_used);
    fprintf(stderr, "LIVE_REWRITE_ALIASES %zu %zu\n", paired, lexical);
}
