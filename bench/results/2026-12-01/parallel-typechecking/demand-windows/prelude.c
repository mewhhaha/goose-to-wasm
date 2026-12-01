/* The format lookup is an ordered scan of symbol names. The worker's
   scan boundary can be moved through the symbol map. Scan the actual
   projected rows so intervening coordinator declarations are included. */
static bool direct_stage_formats(GRef p, GRef c, DeltaChecker *projected_checker) {
    const int table = T_C_format_symbols;
    DeltaChecker worker;
    memcpy(&worker, (const uint8_t *)build_packet + sizeof *build_packet + sizeof(DeltaProgram),
           sizeof worker);
    const int64_t first = projected_checker->C_format_symbol_scan;
    const int64_t raw = worker.C_format_symbol_scan;
    if (first < 0 || raw < 0) return false;
    int64_t end = first;
    if (raw) {
        int64_t moved = known_build_id(O_SYMBOLS, raw - 1);
        if (moved < 0) return false;
        if (moved >= end) end = moved + 1;
    }
    const StateRows symbols = direct_rows[T_P_symbols];
    if (end > symbols.len) return false;
    const int64_t prior = owner_table(p, c, table).len;
    if (end == first) return true;
    const OwnerRows text = owner_table(p, c, T_P_text);
    StateRows formats = direct_copy_table(p, c, table, 8, prior + end - first);
    if (!formats.data) return false;
    int64_t count = prior;
    for (int64_t i = first; i < end; ++i) {
        const int64_t token_id = cell64(symbols.data + (size_t)i * 112, 0);
        if (token_id < 0) continue;
        const uint8_t *token = direct_token(p, c, token_id);
        if (!token) {
            free(formats.data);
            return false;
        }
        const int64_t start = cell32(token, 8), stop = cell32(token, 12);
        if (stop - start != 6) continue;
        const uint8_t *spelling = staged_spelling(text, &build_text.text, start, stop);
        if (!spelling) {
            free(formats.data);
            return false;
        }
        if (!memcmp(spelling, "format", 6))
            live_set_word(formats.data, (size_t)count++ * 8, i);
    }
    formats.len = count;
    direct_rows[table] = formats;
    projected_checker->C_format_symbol_scan = end;
    fprintf(stderr, "LIVE_DIRECT_FORMAT_STAGE %" PRId64 " %" PRId64 "\n", end, count - prior);
    return true;
}
