static bool root_transferred;

static void send_root_input(void) {
    OwnerRows heads = owner_table(checkpoint_program, checkpoint_checker, T_C_root_symbols);
    OwnerRows roots = owner_table(checkpoint_program, checkpoint_checker, T_C_roots);
    int64_t symbol = root_input->symbol;
    int64_t at = cell32(owner_row(heads, symbol + 9, 4), 0);
    size_t count = 0;
    while (at >= 0) {
        const uint8_t *row = owner_row(roots, at, 16);
        int32_t root = cell32(row, 4);
        SPARSE_REQUIRE(count < sizeof root_input->rows / sizeof *root_input->rows &&
                       cell32(row, 0) == -symbol - 10 &&
                       root >= 0 && root < owned->base[O_SYMBOLS]);
        root_input->rows[count].root = root;
        root_input->rows[count].kind = cell32(row, 8);
        ++count;
        at = cell32(row, 12);
    }
    SPARSE_REQUIRE(count > 0);
    root_input->count = count;
    fprintf(stderr, "LIVE_ROOT_INPUT_SEND %" PRIu64 " %" PRId64 " %zu\n", delta_ns(), symbol, count);
    uint8_t ready = 1;
    SPARSE_REQUIRE(write(root_signal[1], &ready, 1) == 1);
    SPARSE_REQUIRE(close(root_signal[1]) == 0);
}

static void receive_root_input(void) {
    uint64_t start = delta_ns();
    uint8_t ready;
    ssize_t n;
    do { n = read(root_signal[0], &ready, 1); } while (n < 0 && errno == EINTR);
    SPARSE_REQUIRE(n == 1 && ready == 1);
    SPARSE_REQUIRE(close(root_signal[0]) == 0);

    const int64_t slot = root_input->symbol + 9;
    const int64_t value = -root_input->symbol - 10;
    DeltaProgram *p = (DeltaProgram *)g_address(checkpoint_program);
    DeltaChecker *c = (DeltaChecker *)g_address(checkpoint_checker);
    OwnerRows heads = owner_table(checkpoint_program, checkpoint_checker, T_C_root_symbols);
    OwnerRows roots = owner_table(checkpoint_program, checkpoint_checker, T_C_roots);
    GRef list = delta_ref(p, c, T_C_roots);
    GRef index = delta_ref(p, c, T_C_root_symbols);
    size_t count = root_input->count;
    SPARSE_REQUIRE(count > 0 && count <= sizeof root_input->rows / sizeof *root_input->rows);
    if (slot < heads.len) SPARSE_REQUIRE(cell32(owner_row(heads, slot, 4), 0) == -1);
    if (slot >= heads.len) {
        g_reserve(index, 3, -1, 0, 4, slot + 1);
        g_set_len(index, 3, -1, 0, slot + 1);
        OwnerRows extended = owner_table(checkpoint_program, checkpoint_checker, T_C_root_symbols);
        memset((uint8_t *)extended.data + heads.len * 4, 0xff, (size_t)(slot + 1 - heads.len) * 4);
    }
    root_input->inserted = roots.len;
    const int64_t end = roots.len + (int64_t)count;
    g_reserve(list, 3, -1, 0, 16, end);
    g_set_len(list, 3, -1, 0, end);
    heads = owner_table(checkpoint_program, checkpoint_checker, T_C_root_symbols);
    roots = owner_table(checkpoint_program, checkpoint_checker, T_C_roots);
    int32_t head = -1;
    for (size_t i = count; i > 0; --i) {
        int32_t id = (int32_t)(end - (int64_t)i);
        int32_t row[] = {(int32_t)value, root_input->rows[i - 1].root, root_input->rows[i - 1].kind, head};
        memcpy((uint8_t *)owner_row(roots, id, 16), row, sizeof row);
        head = id;
    }
    memcpy((uint8_t *)owner_row(heads, slot, 4), &head, 4);
    fprintf(stderr, "LIVE_ROOT_INPUT_RECEIVE %" PRIu64 " %" PRId64 " %zu\n", delta_ns() - start, value, count);
}

static void transfer_root_input(int64_t tag, int64_t fn) {
    if (root_transferred) return;
    if (stream_stage == 0 && tag == 2 && fn == root_input->producer) {
        send_root_input();
        root_transferred = true;
    } else if (stream_stage == 1 && tag == 1 && fn == root_input->consumer) {
        receive_root_input();
        root_transferred = true;
    }
}
