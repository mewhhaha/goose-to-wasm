static void state_relocate(int table, uint8_t *row);

static int32_t checkpoint_extra(OwnerRows extras, OwnerRows direct, OwnerRows hashed, int32_t key) {
    if (key >= 0)
        return key < direct.len ? cell32(owner_row(direct, key, 4), 0) - 1 : -1;
    if (!hashed.len) return -1;
    SPARSE_REQUIRE((hashed.len & (hashed.len - 1)) == 0);
    uint64_t h = (uint64_t)(int64_t)key * UINT64_C(11400714819323198485);
    int64_t slot = (h ^ (h >> 32)) & (uint64_t)(hashed.len - 1);
    for (int64_t checked = 0; checked < hashed.len; checked++) {
        int32_t entry = cell32(owner_row(hashed, slot, 4), 0) - 1;
        if (entry < 0 || cell32(owner_row(extras, entry, 32), 0) == key)
            return entry;
        slot = (slot + 1) & (hashed.len - 1);
    }
    return -1;
}

static void checkpoint_alias_extras(void) {
    OwnedMap *map = &native_maps[O_EXTRAS];
    bool *used = live_prior_usage(map);
    OwnerRows extras = state.before[T_P_node_extras];
    OwnerRows direct = state.before[T_P_node_extra_direct], hashed = state.before[T_P_node_extra_slots];
    LiveAppends worker = live_appends(T_P_node_extras);
    size_t aliases = 0;
    for (int64_t i = worker.first; i < worker.len; i++) {
        if (map->alias[i - map->first] >= 0) continue;
        uint8_t row[32];
        memcpy(row, live_append(worker, i), sizeof row);
        state_relocate(T_P_node_extras, row);
        int32_t key = cell32(row, 0);
        int64_t prior = checkpoint_extra(extras, direct, hashed, key);
        if (prior < map->first || used[prior - map->first]) continue;
        const uint8_t *ordered = owner_row(extras, prior, 32);
        if (!memcmp(ordered, row, sizeof row)) {
            aliases += live_alias(map, used, i, prior);
        } else {
            fprintf(stderr, "LIVE_CHECKPOINT_EXTRA_DIFFERENT %d %" PRId64 " %" PRId64,
                    key, i, prior);
            for (size_t b = 0; b < sizeof row; b++)
                if (ordered[b] != row[b]) fprintf(stderr, " %zu:%u:%u", b, ordered[b], row[b]);
            fputc('\n', stderr);
        }
    }
    free(used);
    fprintf(stderr, "LIVE_CHECKPOINT_EXTRA_MAP %zu\n", aliases);
}
