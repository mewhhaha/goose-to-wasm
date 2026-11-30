/* Trace the active functions for one source declaration on the frozen workload. */
static int64_t cycle_token = -2;

static char cycle_role(void) {
    return delta_child ? 'W' : owned_side == PREDECESSOR ? 'P' : 'M';
}

static void cycle_check(GRef p, GRef c, int64_t fn, int backedge) {
    if (cycle_token == -2) {
        const char *value = getenv("GOOSE_CYCLE_TOKEN");
        cycle_token = value ? strtoll(value, NULL, 10) : -1;
    }
    if (cycle_token < 0 || fn < 0) return;
    DeltaProgram *program = (DeltaProgram *)g_address(p);
    LiveNode entry;
    _Static_assert(sizeof entry == sizeof(g_t17), "checker node layout");
    g_t17 row = look_node(program, fn);
    memcpy(&entry, &row, sizeof entry);
    if (entry.token != cycle_token) return;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    OwnerRows active = owner_table(p, c, T_C_checking);
    OwnerRows tokens = owner_table(p, c, T_P_tokens);
    OwnerRows text = owner_table(p, c, T_P_text);
    int64_t depth = checker->C_checking_count;
    SPARSE_REQUIRE(depth <= active.len);
    char log[16384];
    int written = snprintf(log, sizeof log,
        "CYCLE_%s %c %" PRIu64 " %" PRId64 " %" PRId32 " %" PRId64
        " %" PRId32 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
        backedge ? "BACKEDGE" : "ENTER", cycle_role(), delta_ns(), fn, entry.token,
        entry.flags, entry.type, checker->C_function_node, checker->C_scope, checker->C_need_path, depth);
    if (written < 0 || (size_t)written >= sizeof log) abort();
    int next = snprintf(log + written, sizeof log - (size_t)written, "CYCLE_STACK %c", cycle_role());
    SPARSE_REQUIRE(next > 0);
    written += next;
    for (int64_t i = 0; i < depth; i++) {
        int64_t id = cell64(owner_row(active, i, active.width), 0);
        g_t17 active_node = look_node(program, id);
        int32_t token = active_node.f3;
        int count = 0;
        const char *name = "";
        if (token >= 0 && token < tokens.len) {
            const uint8_t *t = owner_row(tokens, token, 32);
            int32_t start = cell32(t, 8), end = cell32(t, 12);
            if (start >= 0 && end >= start && end <= text.len) {
                count = end - start;
                if (count > 64) count = 64;
                name = (const char *)text.data + start;
            }
        }
        next = snprintf(log + written, sizeof log - (size_t)written,
            " %" PRId64 ":%" PRId32 ":%.*s", id, token, count, name);
        SPARSE_REQUIRE(next >= 0 && (size_t)next + 2 <= sizeof log - (size_t)written);
        written += next;
    }
    log[written++] = '\n';
    if (write(STDERR_FILENO, log, (size_t)written) != written) abort();
}
