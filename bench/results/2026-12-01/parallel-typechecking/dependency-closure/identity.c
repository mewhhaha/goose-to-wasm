static void report_build_frame_key(GRef p, GRef c, char role, int64_t function,
                                   const char *path, int64_t length, int64_t position) {
    const char *selection = getenv("GOOSE_NATIVE_DIRECT_KEY_SOURCE");
    if (!selection || !peer_exchange || position < 0) return;
    char *suffix;
    const int64_t offset = strtoll(selection, &suffix, 10);
    if (suffix == selection || *suffix != ':' || position != offset) return;
    const size_t n = strlen(++suffix);
    if (n > (size_t)length || memcmp(path + length - n, suffix, n)) return;

    const int64_t node_limit = receipt_node_limit, type_limit = receipt_type_limit;
    const int64_t symbol_limit = receipt_symbol_limit;
    const bool structural = structural_instance_keys;
    receipt_node_limit = peer_exchange->node_limit;
    receipt_type_limit = peer_exchange->type_limit;
    receipt_symbol_limit = peer_exchange->symbol_limit;
    structural_instance_keys = true;
    const OwnerView view = emitter_owner_view(p, c);
    const OwnerKey key = emitter_owner_key(&view, function);
    receipt_node_limit = node_limit;
    receipt_type_limit = type_limit;
    receipt_symbol_limit = symbol_limit;
    structural_instance_keys = structural;

    char line[PIPE_BUF];
    int used = snprintf(line, sizeof line, "LIVE_BUILD_FRAME_KEY %c %" PRId64 " %d %u",
                        role, function, key.valid, key.count);
    if (used < 0 || (size_t)used >= sizeof line) return;
    for (size_t i = 0; i < key.count; ++i) {
        const int chars = snprintf(line + used, sizeof line - (size_t)used, " %" PRId64, key.word[i]);
        if (chars < 0 || (size_t)chars >= sizeof line - (size_t)used - 1) return;
        used += chars;
    }
    line[used++] = '\n';
    (void)write(STDERR_FILENO, line, (size_t)used);
}
