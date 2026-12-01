static const size_t head_tables[] = {T_C_effect_lists, T_C_return_root_lists};

static void bind_worker_heads(GRef program, GRef checker) {
    if (!publish_index_tails || stream_packet || !getenv("GOOSE_NATIVE_SPARSE_HEADS")) return;
    const DeltaProgram *p = (const DeltaProgram *)g_address(program);
    const DeltaChecker *c = (const DeltaChecker *)g_address(checker);
    for (size_t i = 0; i < sizeof head_tables / sizeof *head_tables; ++i) {
        GRef ref = delta_ref(p, c, head_tables[i]);
        GArray a = sparse_array(p, c, head_tables[i]);
        SPARSE_REQUIRE(a.region->width == HEAD_WIDTH && !worker_heads[i].header);
        worker_heads[i] = (WorkerHeads){.header = g_ptr(ref), .first = a.len};
    }
}

static int head_slot_order(const void *left, const void *right) {
    const uint32_t a = *(const uint32_t *)left, b = *(const uint32_t *)right;
    return (a > b) - (a < b);
}

static bool pack_worker_heads(size_t table, const uint8_t *rows, int64_t first,
                              int64_t end, SparseDiff *diff) {
    WorkerHeads *heads = NULL;
    for (size_t i = 0; i < sizeof head_tables / sizeof *head_tables; ++i)
        if (table == head_tables[i]) heads = &worker_heads[i];
    if (!heads || !heads->header) return false;
    SPARSE_REQUIRE(heads->first == first && diff->width == HEAD_WIDTH);
    diff->indexed_tail = true;
    diff->index_data = packet_writer->cursor;
    if (heads->count)
        qsort(heads->written, heads->count, sizeof *heads->written, head_slot_order);
    for (size_t i = 0; i < heads->count; ++i) {
        const uint32_t slot = heads->written[i];
        SPARSE_REQUIRE(slot >= first && slot < end);
        const uint8_t *row = rows + (size_t)(slot - first) * HEAD_WIDTH;
        if (!memcmp(row, &empty_head, HEAD_WIDTH)) continue;
        sparse_copy(&slot, sizeof slot);
        sparse_copy(row, HEAD_WIDTH);
        ++diff->index_rows;
    }
    fprintf(stderr, "LIVE_SPARSE_WORKER_HEADS %zu %zu\n", table, heads->count);
    fprintf(stderr, "LIVE_BODY_INDEX_TAIL %zu %" PRId64 " %zu %zu %zu\n",
            table, end - first, diff->index_rows, (size_t)(end - first) * HEAD_WIDTH,
            diff->index_rows * (sizeof(uint32_t) + HEAD_WIDTH));
    return true;
}
