/* Leave the last partial page with the original tracker, including any
   appends that start in that page. */
static void node_rows_start(const SparseBefore *table, char process) {
    SPARSE_REQUIRE(!node_rows.bytes && table->width == 64 &&
                   !((uintptr_t)table->array.data & (native_page - 1)));
    size_t bytes = ((size_t)table->watch * 64) & ~(native_page - 1);
    SPARSE_REQUIRE(bytes && (bytes >> 6) <= UINT32_MAX);
    node_rows.slots = calloc(bytes >> 6, sizeof *node_rows.slots);
    node_rows.dirty = calloc((bytes >> 6) / 64, sizeof *node_rows.dirty);
    node_rows.rows = mmap(NULL, bytes, PROT_READ | PROT_WRITE,
                          MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(node_rows.slots && node_rows.dirty && node_rows.rows != MAP_FAILED);
    SPARSE_REQUIRE(mprotect(table->array.data, bytes, PROT_READ) == 0);
    node_rows.base = (uintptr_t)table->array.data;
    node_rows.bytes = bytes;
    fprintf(stderr, "LIVE_BODY_ROWS_START %c %zu\n", process, bytes / 64);
}

static void node_rows_flush(void) {
    if (!node_rows.bytes) return;
    uint64_t start = delta_ns();
    SPARSE_REQUIRE(mprotect((void *)node_rows.base, node_rows.bytes, PROT_READ | PROT_WRITE) == 0);
    size_t changed = 0;
    for (size_t word = 0; word < node_rows.bytes / 4096; ++word) {
        uint64_t mask = node_rows.dirty[word];
        while (mask) {
            size_t row = word * 64 + (size_t)__builtin_ctzll(mask);
            mask &= mask - 1;
            uint8_t *before = (uint8_t *)(node_rows.base + row * 64);
            const uint8_t *after = node_overlay_read(g_ref(before));
            if (memcmp(before, after, 64)) {
                memcpy(before, after, 64);
                ++changed;
            }
        }
    }
    SPARSE_REQUIRE(munmap(node_rows.rows, node_rows.bytes) == 0);
    node_rows.bytes = 0;
    free(node_rows.slots);
    free(node_rows.dirty);
    fprintf(stderr, "LIVE_BODY_ROWS_FLUSH %zu %zu %" PRIu64 "\n",
            node_rows.count, changed, delta_ns() - start);
    node_rows.count = 0;
}

static bool node_rows_requested(bool worker) {
    const char *mode = getenv("GOOSE_EARLY_NODE_ROWS");
    return mode && (!strcmp(mode, "both") || !strcmp(mode, worker ? "workers" : "coordinator"));
}
