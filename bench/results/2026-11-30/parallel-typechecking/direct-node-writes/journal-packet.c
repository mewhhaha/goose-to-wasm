static int node_journal_mode;

static void node_journal_start(const SparseBefore *table) {
    SPARSE_REQUIRE(table->watch > 0 && table->width == JOURNAL_NODE_WIDTH);
    size_t rows = (size_t)table->watch;
    SPARSE_REQUIRE(rows <= SIZE_MAX / JOURNAL_NODE_WIDTH - 63);
    size_t extent = rows * JOURNAL_NODE_WIDTH;
    node_journal_words = calloc((rows + 63) / 64, sizeof *node_journal_words);
    node_journal_old = mmap(NULL, extent, PROT_READ | PROT_WRITE,
                            MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(node_journal_words && node_journal_old != MAP_FAILED);
    node_journal_first = (uintptr_t)table->array.data;
    node_journal_limit = extent;
}

static void node_journal_audit(size_t row, const uint8_t *before) {
    const uint64_t word = node_journal_words[row / 64];
    const uint64_t bit = UINT64_C(1) << (row % 64);
    if (!(word & bit) ||
        memcmp(node_journal_old + row * JOURNAL_NODE_WIDTH, before, JOURNAL_NODE_WIDTH)) {
        fprintf(stderr, "NATIVE_JOURNAL_MISS %zu %u\n", row, (word & bit) != 0);
        _exit(88);
    }
}

static void node_journal_pack(GArray nodes, const SparseBefore *before, SparseDiff *diff) {
    SPARSE_REQUIRE(node_journal_first == (uintptr_t)nodes.data);
    size_t rows = (size_t)before->watch;
    for (size_t block = 0; block < (rows + 63) / 64; block++) {
        uint64_t bits = node_journal_words[block];
        while (bits) {
            size_t row = block * 64 + (unsigned)__builtin_ctzll(bits);
            bits &= bits - 1;
            const uint8_t *old = node_journal_old + row * JOURNAL_NODE_WIDTH;
            const uint8_t *now = nodes.data + row * JOURNAL_NODE_WIDTH;
            if (!memcmp(old, now, JOURNAL_NODE_WIDTH)) continue;
            SPARSE_REQUIRE(row <= UINT32_MAX);
            uint32_t index = (uint32_t)row;
            sparse_copy(&index, sizeof index);
            if (sparse_compact_node(T_P_nodes)) {
                sparse_node_record(old, now, pack_live_nodes, T_P_nodes, index);
            } else {
                sparse_copy(old, JOURNAL_NODE_WIDTH);
                sparse_copy(now, JOURNAL_NODE_WIDTH);
            }
            diff->count++;
            native_shared->changed_rows++;
        }
    }
    native_shared->node_journal_entries = node_journal_count;
    native_shared->node_journal_changes = diff->count;
}
