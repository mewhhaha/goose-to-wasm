/* The selected declaration is process<S> in the frozen Blot2 dependency CLI.
 * The ordinary specialization call supplies the binding used for this probe. */
enum { CLI_OFF, CLI_TRACE, CLI_EARLY, CLI_AFTER, CLI_TARGET = 898613 };
static bool first_cli_speculating, first_cli_keys;

static int first_cli_option(void) {
    static int mode = -1;
    if (mode >= 0) return mode;
    const char *request = combined_first_getenv("GOOSE_CLI_SLICE");
    mode = CLI_OFF;
    if (request && !strcmp(request, "trace")) mode = CLI_TRACE;
    if (request && !strcmp(request, "early")) mode = CLI_EARLY;
    if (request && !strcmp(request, "after")) mode = CLI_AFTER;
    first_cli_keys = mode && combined_first_getenv("GOOSE_CLI_KEYS");
    return mode;
}

static FirstCliStamp first_cli_enter(GRef p, GRef c, int64_t target, GRef list_ref, int64_t token) {
    if (target != CLI_TARGET || !first_cli_option() ||
        (!first_cli_speculating && (first_delta_child || delta_child))) return (FirstCliStamp){0};
    char role = first_cli_speculating ? 'W' : 'P';
    const g_t153 *list = (const g_t153 *)g_address(list_ref);
    first_OwnerRows bindings = first_owner_table(p, c, T_C_binding_work);
    first_OwnerRows types = first_owner_table(p, c, T_P_types);
    int64_t row = list->f0;
    for (int64_t i = 0; i < list->f2; ++i) {
        const uint8_t *binding = first_owner_row(bindings, row, 25);
        const int64_t param = first_cell64(binding, 0), type = first_cell64(binding, 8);
        int64_t kind = -1, decl = -1;
        if (!binding[24] && type >= 0 && type < types.len) {
            const uint8_t *t = first_owner_row(types, type, 173);
            kind = first_cell64(t, 0);
            decl = first_cell64(t, 24);
        }
        fprintf(stderr, "LIVE_CLI_BINDING %c %" PRId64 " %" PRId64 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 " %u\n",
                role, token, i, param, type, kind, decl, binding[24]);
        row = first_cell64(binding, 16);
    }
    return (FirstCliStamp){
        .start = first_delta_ns(), .program = p, .checker = c,
        .frames = first_owner_table(p, c, T_C_need_frames).len,
        .specs = first_owner_table(p, c, T_C_specializations).len,
        .nodes = first_owner_table(p, c, T_P_nodes).len,
        .diagnostics = first_owner_table(p, c, T_P_diagnostics).len,
        .warnings = first_owner_table(p, c, T_P_warnings).len,
    };
}

static void first_cli_exit(FirstCliStamp *stamp) {
    if (!stamp->start) return;
    const uint64_t end = first_delta_ns();
    GRef p = stamp->program, c = stamp->checker;
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    first_OwnerRows rows = first_owner_table(p, c, T_C_specializations);
    first_OwnerRows frames = first_owner_table(p, c, T_C_need_frames);
    char role = first_cli_speculating ? 'W' : 'P';
    fprintf(stderr, "LIVE_CLI_BODY %c %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            role, stamp->start, end, rows.len - stamp->specs, frames.len - stamp->frames,
            nodes.len - stamp->nodes, first_owner_table(p, c, T_P_diagnostics).len - stamp->diagnostics,
            first_owner_table(p, c, T_P_warnings).len - stamp->warnings);
    if (!first_cli_keys) return;
    for (int64_t i = stamp->specs; i < rows.len; ++i) {
        const uint8_t *spec = first_owner_row(rows, i, 56);
        const uint8_t *decl = first_owner_row(nodes, first_cell64(spec, 0), 64);
        fprintf(stderr, "LIVE_CLI_KEY %c %" PRId64 " %d %d %" PRId64 " %016" PRIx64 "\n",
                role, i - stamp->specs, first_cell32(decl, 16), first_cell32(decl, 20),
                first_cell64(spec, 24), (uint64_t)first_cell64(spec, 32));
    }
}

static void first_cli_run(int64_t base, GRef p, GRef c) {
    const char *seed = combined_first_getenv("GOOSE_CLI_BINDING");
    int64_t token, parameter, type, kind, declaration;
    char extra;
    if (!seed || sscanf(seed, "%" SCNd64 ":%" SCNd64 ":%" SCNd64 ":%" SCNd64 ":%" SCNd64 "%c",
                        &token, &parameter, &type, &kind, &declaration, &extra) != 5) {
        fputs("LIVE_CLI_UNAVAILABLE seed\n", stderr);
        return;
    }
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    first_OwnerRows types = first_owner_table(p, c, T_P_types);
    first_OwnerRows tokens = first_owner_table(p, c, 3);
    if (CLI_TARGET >= nodes.len || parameter < 0 || parameter >= nodes.len ||
        token < 0 || token >= tokens.len || type < 0 || type >= types.len) {
        fprintf(stderr, "LIVE_CLI_UNAVAILABLE cursors %" PRId64 " %" PRId64 "\n",
                nodes.len, types.len);
        return;
    }
    const uint8_t *ty = first_owner_row(types, type, 173);
    if (first_cell64(ty, 0) != kind || first_cell64(ty, 24) != declaration) {
        fputs("LIVE_CLI_UNAVAILABLE type\n", stderr);
        return;
    }
    first_cli_speculating = true;
    g_t153 list = {-1, -1, 0};
    g_t152 binding = {parameter, type, -1, 0};
    g_fn46958(base, c, g_ref(&list), binding);
    int64_t result = g_fn96308(base, p, c, CLI_TARGET, g_ref(&list), token);
    fprintf(stderr, "LIVE_CLI_RESULT %" PRId64 "\n", result);
}

/* Preserve the packet's file-backed input before the worker appends again.
 * Reuse the same bytes via MAP_PRIVATE and fault only pages the slice writes. */
static bool first_cli_private_appends(GRef p, GRef c) {
    for (size_t i = 0; i < first_append_table_count; ++i) {
        const size_t table = first_append_tables[i];
        if (!first_append_window[table].capacity) continue;
        if (first_owner_table(p, c, table).data != first_sparse_before[table].array.data)
            return false;
    }
    for (size_t i = 0; i < first_append_table_count; ++i) {
        const size_t table = first_append_tables[i];
        const size_t capacity = first_append_window[table].capacity;
        if (!capacity) continue;
        const size_t mask = first_native_page - 1;
        const size_t partial = first_append_window[table].start;
        const size_t first_page = partial ? first_native_page : 0;
        const first_SparseBefore *before = &first_sparse_before[table];
        const size_t prefix = (size_t)before->array.len * (size_t)before->width;
        uint8_t *at = before->array.data + ((prefix + mask) & ~mask);
        const size_t file = first_append_window[table].file_base + first_page;
        if (mmap(at, capacity - first_page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_FIXED,
                 first_append_fd, (off_t)file) != at)
            return false;
    }
    return true;
}

static void first_cli_after_publish(int64_t base, GRef p, GRef c) {
    if (first_dual_snapshot || !first_cli_private_appends(p, c)) {
        fputs("LIVE_CLI_UNAVAILABLE private-views\n", stderr);
        return;
    }
    first_owned_side = -1;
    first_owned = NULL;
    first_prepare_ordered_tape = NULL;
    first_track_expansion_clones = false;
    first_native_shared = NULL;
    first_owner_stop();
    first_cli_run(base, p, c);
}
