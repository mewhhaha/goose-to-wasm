/* Frozen-input shadow probe. Copy the full prefix to check for writes through
   any active caller list before allowing the append tail to be rewound. */
static ScratchMark scratch_mark(GRef p, GRef c, int64_t fn) {
    if (!getenv("GOOSE_ENGINE_SCRATCH_TRIM") ||
        (fn != 244625 && fn != 286275 && fn != 294074)) return (ScratchMark){0};
    const OwnerRows rows = owner_table(p, c, T_C_integer_work);
    SPARSE_REQUIRE(rows.width == 16 && rows.len > 0);
    const size_t bytes = (size_t)rows.len * rows.width;
    uint8_t *prefix = malloc(bytes);
    SPARSE_REQUIRE(prefix);
    memcpy(prefix, rows.data, bytes);
    return (ScratchMark){prefix, rows.len};
}

static bool scratch_root_above(g_t153 list, int64_t limit) {
    return list.f0 >= limit || list.f1 >= limit;
}

static bool scratch_roots_live(GRef p, GRef c, int64_t limit) {
    const DeltaChecker *state = (const DeltaChecker *)g_address(c);
    if (state->C_type_chain >= limit ||
        scratch_root_above(state->C_implicit_types, limit) ||
        scratch_root_above(state->C_default_fields, limit) ||
        scratch_root_above(state->C_defers, limit) ||
        scratch_root_above(state->C_defer_mentions, limit)) return true;
    const OwnerRows loops = owner_table(p, c, T_C_loop_stack);
    SPARSE_REQUIRE(state->C_loop_count >= 0 && state->C_loop_count <= loops.len);
    for (int64_t i = 0; i < state->C_loop_count; ++i) {
        const uint8_t *row = owner_row(loops, i, loops.width);
        if (cell64(row, 32) >= limit || cell64(row, 40) >= limit) return true;
    }
    const OwnerRows pointees = owner_table(p, c, T_C_pointees);
    for (int64_t i = 0; i < pointees.len; ++i)
        if (cell64(owner_row(pointees, i, 24), 16) >= limit) return true;
    return false;
}

static void scratch_rewind(GRef p, GRef c, int64_t fn, ScratchMark mark) {
    if (!mark.prefix) return;
    const OwnerRows rows = owner_table(p, c, T_C_integer_work);
    SPARSE_REQUIRE(rows.width == 16 && rows.len >= mark.length);
    const bool prefix_equal = !memcmp(mark.prefix, rows.data, (size_t)mark.length * rows.width);
    const bool live = scratch_roots_live(p, c, mark.length);
    free(mark.prefix);
    if (rows.len == mark.length) return;
    if (prefix_equal && !live) {
        const GRef ref = delta_ref(g_address(p), g_address(c), T_C_integer_work);
        g_set_len(ref, 3, -1, 0, mark.length);
    }
    fprintf(stderr, "LIVE_ENGINE_LANE_TRIM %d %" PRId64 " %" PRId64 " %d %d\n",
            engine_side, fn, rows.len - mark.length, prefix_equal, live);
}
