static bool state_is_format_symbol(int64_t symbol) {
    int64_t token = cell64(state_row(T_P_symbols, symbol, 112), 0);
    StateRows tokens = state_view(T_P_tokens);
    if (token < 0 || token >= tokens.len) return false;
    const uint8_t *t = tokens.data + (size_t)token * 32;
    int32_t start = cell32(t, 8), end = cell32(t, 12);
    if (end - start != 6) return false;
    StateRows text = state_view(T_P_text);
    SPARSE_REQUIRE(start >= 0 && end <= text.len);
    return !memcmp(text.data + start, "format", 6);
}

static void state_format_index(DeltaChecker *c) {
    int64_t scan = native_shared->c.C_format_symbol_scan;
    if (scan == sparse_c.C_format_symbol_scan) return;
    int64_t end = c->C_format_symbol_scan;
    for (int64_t i = sparse_c.C_format_symbol_scan; i < scan; i++) {
        int64_t next = live_node_id(O_SYMBOLS, i) + 1;
        if (next > end) end = next;
    }
    int64_t start = c->C_format_symbol_scan;
    if (end <= start) return;
    int64_t prior = state.before[T_C_format_symbols].len, len = prior;
    for (int64_t id = start; id < end; id++) {
        if (state_is_format_symbol(id)) len++;
    }
    if (len > prior) {
        StateRows out = state_size(T_C_format_symbols, 8, len);
        for (int64_t id = start; id < end; id++) {
            if (state_is_format_symbol(id))
                live_set_word(out.data, (size_t)prior++ * 8, id);
        }
        SPARSE_REQUIRE(prior == len);
    }
    c->C_format_symbol_scan = end;
}
