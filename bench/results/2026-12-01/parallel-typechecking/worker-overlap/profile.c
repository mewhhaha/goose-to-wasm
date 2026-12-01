static bool profile_worker_overlap;
static void capture_overlap_tokens(OwnedTape *t, GRef p, GRef c) {
    OwnerRows nodes = owner_table(p, c, own_table[O_NODES]);
    for (int32_t i = 0; i < t->count; ++i) {
        const OwnedEvent *e = &t->events[i];
        if (!e->start_ns || !e->end_ns) continue;
        t->overlap_tokens[i] = cell32(owner_row(nodes, e->function, 64), 20);
    }
}

static void report_overlap_tape(const OwnedTape *t, const char *role,
                                int64_t common_nodes, GRef p, GRef c) {
    OwnerRows tokens = owner_table(p, c, 3);
    OwnerRows sources = owner_table(p, c, 2);
    OwnerRows text = owner_table(p, c, 0);
    for (int32_t i = 0; i < t->count; ++i) {
        const OwnedEvent *e = &t->events[i];
        if (e->category != 1 || !e->start_ns || !e->end_ns) continue;
        // A specialization shares its declaration's source token. Only
        // display tokens that can be resolved in the coordinator's tables.
        int32_t token = t->overlap_tokens[i], line = -1;
        const char *path = "-", *name = "-";
        int path_len = 1, name_len = 1;
        if (token >= 0 && token < tokens.len && token < owned->base[O_TOKENS]) {
            const uint8_t *tok = owner_row(tokens, token, 32);
            uint16_t source;
            memcpy(&source, tok + 28, sizeof source);
            int32_t start = cell32(tok, 8), end = cell32(tok, 12);
            if (source < sources.len && start >= 0 && end <= text.len && end >= start) {
                const uint8_t *file = owner_row(sources, source, sources.width);
                int64_t at = cell64(file, 0), len = cell64(file, 8);
                if (at >= 0 && len > 0 && len < 512 && at <= text.len - len) {
                    path = (const char *)text.data + at;
                    path_len = (int)len;
                }
                line = cell32(tok, 24);
                name = (const char *)text.data + start;
                name_len = end - start < 80 ? end - start : 80;
            }
        }
        char record[1024];
        int size = snprintf(record, sizeof record,
                            "LIVE_OVERLAP_BODY %s %d %" PRId64 " %" PRIu64 " %" PRIu64
                            " %d %d %d\t%.*s\t%.*s",
                            role, i, e->function, e->start_ns, e->end_ns,
                            (int)(e->function >= common_nodes), token, line,
                            path_len, path, name_len, name);
        assert(size > 0 && (size_t)size < sizeof record && size < PIPE_BUF);
        for (int j = 0; j < size; ++j)
            if (record[j] == '\n' || record[j] == '\r') record[j] = ' ';
        record[size++] = '\n';
        ssize_t sent;
        do { sent = write(STDERR_FILENO, record, (size_t)size); } while (sent < 0 && errno == EINTR);
        assert(sent == size);
    }
}
