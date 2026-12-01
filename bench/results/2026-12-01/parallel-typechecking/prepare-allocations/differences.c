static bool prepare_report_differences;

static void prepare_symbol_differences(GRef p, GRef c) {
    StateRows projected = state_view(T_P_symbols);
    OwnerRows ordered = owner_table(p, c, T_P_symbols);
    SPARSE_REQUIRE(projected.width == 112 && ordered.width == 112);
    int64_t first = -1;
    int64_t limit = projected.len < ordered.len ? projected.len : ordered.len;
    for (int64_t i = 0; i < limit; ++i) {
        if (memcmp(projected.data + (size_t)i * 112, owner_row(ordered, i, 112), 112)) {
            first = i;
            break;
        }
    }
    fprintf(stderr, "LIVE_PREP_SYMBOL_LENGTH %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            state.before[T_P_symbols].len, projected.len, ordered.len, first);
    for (int64_t i = first; i >= 0 && i < limit && i < first + 20; ++i) {
        const uint8_t *rows[] = {projected.data + (size_t)i * 112, owner_row(ordered, i, 112)};
        for (size_t mode = 0; mode < 2; ++mode) {
            const uint8_t *r = rows[mode];
            fprintf(stderr, "LIVE_PREP_SYMBOL %zu %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                    mode, i, cell64(r, 0), cell64(r, 8), cell64(r, 16), cell64(r, 24),
                    cell64(r, 40), cell64(r, 104));
        }
    }
}

static void prepare_node_differences(OwnerRows serial) {
    size_t fields[LF_COUNT] = {0}, rows = 0;
    int64_t last = -1, first = -1;
    int64_t limit = serial.len < live_projected_len ? serial.len : live_projected_len;
    for (int64_t i = 0; i < limit; ++i) {
        const uint8_t *a = (const uint8_t *)&live_projected[i];
        const uint8_t *b = owner_row(serial, i, 64);
        if (!memcmp(a, b, 64)) continue;
        if (first < 0) first = i;
        last = i;
        rows++;
        for (int field = 0; field < LF_COUNT; ++field) {
            const size_t at = live_fields[field].offset, width = live_fields[field].width;
            if (memcmp(a + at, b + at, width)) fields[field]++;
        }
    }
    fprintf(stderr, "LIVE_PREP_NODE_DIFF %zu %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64,
            rows, first, last, live_projected_len, serial.len);
    for (int i = 0; i < LF_COUNT; ++i) fprintf(stderr, " %zu", fields[i]);
    fputc('\n', stderr);
}
