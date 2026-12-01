static int64_t prepare_symbol_prefix = -1;
static int64_t prepare_symbol_base = -1;
static bool prepare_symbol_enabled;

static void supply_prepare_symbol_prefix(GRef c, int64_t fn) {
    if (!prepare_symbol_enabled || prepare_symbol_prefix >= 0 ||
        owned_side != WORKER || stream_stage != 1 || fn != 877958)
        return;

    prepare_symbol_base = prepare_root_head(c, -3322);
    SPARSE_REQUIRE(prepare_symbol_base >= 0 && prepare_symbol_base < owned->base[O_ROOTS]);
    prepare_symbol_prefix = prepare_roots(c).len;
    for (size_t i = 0; i < sizeof prefix_roots / sizeof *prefix_roots; ++i) {
        SPARSE_REQUIRE(prefix_roots[i] >= 0 && prefix_roots[i] < owned->base[O_SYMBOLS]);
        g_fn52267(0, c, -3322, prefix_roots[i], 1);
    }
    SPARSE_REQUIRE(prepare_roots(c).len ==
                   prepare_symbol_prefix + (int64_t)(sizeof prefix_roots / sizeof *prefix_roots));
    fprintf(stderr, "LIVE_PREP_PREFIX_WORKER %" PRId64 " %" PRId64 "\n",
            prepare_symbol_base, prepare_symbol_prefix);
}

static void alias_prepare_symbol_prefix(void) {
    if (!prepare_symbol_enabled || stream_stage != 1) return;
    OwnedMap *map = &native_maps[O_ROOTS];
    OwnerRows heads = state.before[T_C_root_symbols], rows = state.before[T_C_roots];
    int64_t at = cell32(owner_row(heads, 3321, 4), 0);
    int64_t ordered[sizeof prefix_roots / sizeof *prefix_roots];
    for (size_t i = sizeof ordered / sizeof *ordered; i > 0; --i) {
        SPARSE_REQUIRE(at >= map->first && at < map->plen);
        const uint8_t *row = owner_row(rows, at, 16);
        SPARSE_REQUIRE(cell32(row, 0) == -3322 && cell32(row, 4) == prefix_roots[i - 1] &&
                       cell32(row, 8) == 1);
        ordered[i - 1] = at;
        at = cell32(row, 12);
    }
    // Locate the worker rows by their unchanged shared tail and exact records.
    bool *used = live_prior_usage(map);
    int64_t first = -1;
    for (int64_t candidate = map->first; candidate < map->wlen; ++candidate) {
        const uint8_t *row = state_worker_row(T_C_roots, candidate, NULL);
        if (row && cell32(row, 0) == -3322 && cell32(row, 4) == prefix_roots[0] &&
            cell32(row, 8) == 1 && cell32(row, 12) == at) {
            SPARSE_REQUIRE(first < 0);
            first = candidate;
        }
    }
    SPARSE_REQUIRE(at >= 0 && at < map->first && first >= map->first &&
                   first + (int64_t)(sizeof ordered / sizeof *ordered) <= map->wlen);
    for (size_t i = 0; i < sizeof ordered / sizeof *ordered; ++i) {
        const int64_t local = first + (int64_t)i;
        const uint8_t *raw = state_worker_row(T_C_roots, local, NULL);
        const uint8_t *row = owner_row(rows, ordered[i], 16);
        SPARSE_REQUIRE(raw && !memcmp(raw, row, 12) &&
                       cell32(raw, 12) == (i ? local - 1 : at));
        int64_t existing = map->alias[local - map->first];
        if (existing != ordered[i]) {
            if (existing >= 0 || used[ordered[i] - map->first]) {
                fprintf(stderr, "LIVE_PREP_PREFIX_CONFLICT %zu %" PRId64 " %" PRId64
                                " %" PRId64 " %d\n", i, local, existing, ordered[i],
                        used[ordered[i] - map->first]);
                abort();
            }
            SPARSE_REQUIRE(live_alias(map, used, local, ordered[i]));
        }
    }
    free(used);
    fprintf(stderr, "LIVE_PREP_PREFIX_ORDERED %" PRId64 " %" PRId64 " %zu\n",
            at, first, sizeof ordered / sizeof *ordered);
}
