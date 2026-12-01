static char prepare_root_role(void) {
    if (prepare_ordered_tape) return 'S';
    if (owned_side == WORKER) return stream_stage == 0 ? 'F' : 'W';
    if (owned_side == PREDECESSOR) return 'P';
    return '-';
}

static int32_t prepare_root_head(GRef checker, int64_t value) {
    size_t table = value < 0 ? T_C_root_symbols : T_C_root_nodes;
    int64_t index = value < 0 ? -value - 1 : value;
    OwnerRows heads = owner_rows(delta_ref(NULL, g_address(checker), table));
    return index >= heads.len ? -1 : cell32(owner_row(heads, index, 4), 0);
}

static void prepare_root_record(GRef c, const char *event, int64_t fn, int64_t value, int64_t head) {
    OwnerRows roots = owner_rows(delta_ref(NULL, g_address(c), T_C_roots));
    size_t count = 0;
    int32_t selected = -1;
    for (int64_t at = head; at >= 0;) {
        const uint8_t *row = owner_row(roots, at, 16);
        if (cell32(row, 4) == 3116 && cell32(row, 8) == 1) selected = (int32_t)at;
        ++count;
        at = cell32(row, 12);
    }
    const uint8_t *first = head < 0 ? NULL : owner_row(roots, head, 16);
    char line[256];
    int length = snprintf(line, sizeof line, "LIVE_PREP_ROOT %c %d %s %" PRIu64 " %" PRId64
                          " %" PRId64 " %" PRId64 " %zu %d %d\n",
                          prepare_root_role(), stream_stage, event, delta_ns(), fn, value, head,
                          count, selected, first ? cell32(first, 4) : -1);
    SPARSE_REQUIRE(length > 0 && (size_t)length < sizeof line);
    ssize_t sent;
    do { sent = write(STDERR_FILENO, line, (size_t)length); }
    while (sent < 0 && errno == EINTR);
    SPARSE_REQUIRE(sent == length);
}

static bool prepare_root_watching;
static void prepare_root_watch(GRef c, int64_t value, int64_t head) {
    if (!prepare_root_watching) return;
    if (value != -4827 && value != -3322 && value != -24989 &&
        value != 362357 && value != 877981)
        return;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    prepare_root_record(c, "write", checker->C_function_node, value, head);
}

static void prepare_root_boundary(GRef c, int64_t tag, int64_t fn, bool after) {
    if (!prepare_root_watching || (tag != 1 && tag != 2)) return;
    if (fn != 362578 && fn != 1037136 && fn != 1028544 && fn != 877958) return;
    const char *event = tag == 1 ? (after ? "entered" : "enter") :
                                   (after ? "exited" : "exit");
    prepare_root_record(c, event, fn, -4827, prepare_root_head(c, -4827));
    prepare_root_record(c, event, fn, -3322, prepare_root_head(c, -3322));
}
