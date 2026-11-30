/* Explain the first binding conflict without changing the merge decision. */
static void report_binding_symbol(const char *side, const uint8_t *row) {
    fprintf(stderr, "LIVE_BINDING_SYMBOL %s", side);
    for (size_t off = 0; off < 112; off += 8)
        fprintf(stderr, " %" PRId64, cell64(row, off));
    fputc('\n', stderr);
}

static void report_binding(const uint8_t *node, uint32_t pos, uint16_t mask,
                           int32_t prior, int32_t raw, int32_t mapped) {
    const OwnedMap *map = &native_maps[O_SYMBOLS];
    const OwnedMap *nodes = &native_maps[O_NODES];
    OwnerRows symbols = owner_table(state.p, state.c, T_P_symbols);
    LiveAppends work = live_appends(T_P_symbols);
    const uint8_t *candidate = NULL;
    if (raw >= work.first && raw < work.len)
        candidate = live_append(work, raw);
    else if (raw >= 0 && raw < work.first && raw < symbols.len)
        candidate = owner_row(symbols, raw, 112);
    fprintf(stderr, "LIVE_BINDING_CONFLICT %" PRIu32 " %u %d %d %d %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 "\n", pos, mask, prior, raw, mapped,
            map->first, map->wlen, map->plen, nodes->first);
    fprintf(stderr, "LIVE_BINDING_NODE %" PRId64 " %" PRId64,
            cell64(node, 0), cell64(node, 8));
    for (size_t off = 16; off < 64; off += 4)
        fprintf(stderr, " %d", cell32(node, off));
    fputc('\n', stderr);
    if (prior >= 0 && prior < symbols.len)
        report_binding_symbol("ordered", owner_row(symbols, prior, 112));
    if (candidate) report_binding_symbol("worker", candidate);

    OwnerRows tokens = owner_table(state.p, state.c, T_P_tokens);
    OwnerRows text = owner_table(state.p, state.c, T_P_text);
    int32_t token = cell32(node, 20);
    if (token >= 0 && token < tokens.len) {
        const uint8_t *t = owner_row(tokens, token, 32);
        int32_t start = cell32(t, 16);
        int32_t len = cell32(t, 20);
        fprintf(stderr, "LIVE_BINDING_TOKEN %d %d %d %d", token, cell32(t, 8),
                cell32(t, 12), cell32(t, 24));
        if (start >= 0 && len > 0 && len < 80 && (int64_t)start + len <= text.len)
            fprintf(stderr, " %.*s", len, (const char *)text.data + start);
        fputc('\n', stderr);
    }
}
