/* Use the common syntax prefix as an anchor for checked lexical scopes. */
static void live_scope_aliases(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_SCOPE_ALIASES")) return;
    OwnedMap *map = &native_maps[O_SCOPES];
    bool *used = live_prior_usage(map);
    const SparseDiff *delta = &native_shared->tables[T_P_nodes];
    const uint8_t *data = native_shared->data + delta->mutations;
    const uint8_t *end = native_shared->data + delta->appended;
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    OwnerRows scopes = owner_table(p, c, T_C_scopes);
    LiveAppends worker_scopes = live_appends(T_C_scopes);
    size_t anchored = 0, lexical = 0;
    for (int64_t i = 0; i < delta->count; i++) {
        SPARSE_REQUIRE(end - data >= 6);
        uint32_t node;
        uint16_t mask;
        memcpy(&node, data, 4);
        memcpy(&mask, data + 4, 2);
        data += 6;
        const uint8_t *prior_node = owner_row(nodes, node, 64);
        int32_t kind = cell32(prior_node, 16), token = cell32(prior_node, 20);
        int32_t original = 0, local = -1;
        unsigned bits = mask & ((1U << LF_COUNT) - 1);
        while (bits) {
            unsigned field = (unsigned)__builtin_ctz(bits);
            bits &= bits - 1;
            size_t width = field < 2 ? 8 : 4;
            SPARSE_REQUIRE((size_t)(end - data) >= 2 * width + (field == LF_AUX));
            if (field == LF_KIND) kind = cell32(data, 4);
            if (field == LF_TOKEN) token = cell32(data, 4);
            if (field == LF_SCOPE) {
                original = cell32(data, 0);
                local = cell32(data, 4);
            }
            data += 2 * width + (field == LF_AUX);
        }
        int32_t canonical = cell32(prior_node, 56);
        if (original != -1 || local < map->first || local >= map->wlen ||
            canonical < map->first || canonical >= map->plen ||
            kind != cell32(prior_node, 16) ||
            !known_id_equal(O_TOKENS, token, cell32(prior_node, 20)))
            continue;
        if (map->alias[local - map->first] >= 0 || used[canonical - map->first])
            continue;
        DeclarationScopePair path[64];
        size_t count = 0;
        if (!lexical_scope_path(worker_scopes, scopes, used, local, canonical, path, &count))
            continue;
        anchored++;
        while (count) {
            DeclarationScopePair pair = path[--count];
            lexical += live_alias(map, used, pair.worker, pair.prior);
        }
    }
    SPARSE_REQUIRE(data == end);
    free(used);
    fprintf(stderr, "LIVE_SCOPE_ALIASES %zu %zu\n", anchored, lexical);
}
