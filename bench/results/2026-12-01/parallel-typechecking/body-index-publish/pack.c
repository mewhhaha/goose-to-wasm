static bool publish_index_tails;
static int indexed_by(int table);
static void state_default(int table, uint8_t *out, size_t width);

/* The ordinary checker owns dense lookups. Its publication only needs
   the values different from an empty slot and the final logical length. */
static bool worker_index_tail(size_t table) {
    /* The variable lookup is dense and used to find aliases before
       canonical IDs exist. Keep its directly addressable representation. */
    return publish_index_tails && table != T_C_variable_lookup && indexed_by((int)table) >= 0;
}

static void pack_index_tail(size_t table, const uint8_t *rows, int64_t first,
                            int64_t end, SparseDiff *diff) {
    const size_t width = (size_t)diff->width;
    const int64_t count = end - first;
    uint8_t empty[SPARSE_WIDTH];
    state_default((int)table, empty, width);
    diff->indexed_tail = true;
    SPARSE_REQUIRE(end - 1 <= UINT32_MAX);
    for (int64_t i = 0; i < count; ++i) {
        const uint8_t *row = rows + (size_t)i * width;
        if (!memcmp(row, empty, width)) continue;
        const uint32_t slot = (uint32_t)(first + i);
        sparse_copy(&slot, sizeof slot);
        sparse_copy(row, width);
        ++diff->index_rows;
    }
    fprintf(stderr, "LIVE_BODY_INDEX_TAIL %zu %" PRId64 " %zu %zu %zu\n",
            table, count, diff->index_rows, (size_t)count * width,
            diff->index_rows * (sizeof(uint32_t) + width));
}
