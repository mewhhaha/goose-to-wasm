typedef struct {
    uint8_t *bytes;
    size_t size, records;
} EncodedIndexTail;

typedef struct {
    GRef p, c;
    EncodedIndexTail tables[DELTA_TABLES];
} IndexTailEncoder;

static void *encode_index_tails(void *argument) {
    IndexTailEncoder *work = argument;
    DeltaProgram *p = (DeltaProgram *)g_address(work->p);
    DeltaChecker *c = (DeltaChecker *)g_address(work->c);
    PacketWriter writer = {0};
    packet_writer = &writer;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        if (!worker_index_tail(table)) continue;
        const SparseBefore *before = &sparse_before[table];
        GArray a = sparse_array(p, c, table);
        const int64_t first = before->array.len;
        if (a.len <= first) continue;
        const size_t width = (size_t)a.region->width;
        const size_t count = (size_t)(a.len - first);
        SPARSE_REQUIRE(width > 0 && width <= SPARSE_WIDTH &&
                       count <= (SIZE_MAX - 1) / (sizeof(uint32_t) + width));
        const size_t capacity = count * (sizeof(uint32_t) + width);
        uint8_t *bytes = malloc(capacity + 1);
        SPARSE_REQUIRE(bytes);
        writer = (PacketWriter){.limit = capacity, .temporary = bytes};
        SparseDiff diff = {.width = (int64_t)width};
        pack_index_tail(table, a.data + (size_t)first * width, first, a.len, &diff);
        work->tables[table] = (EncodedIndexTail){bytes, writer.cursor, diff.index_rows};
    }
    packet_writer = NULL;
    return NULL;
}

static void publish_encoded_indexes(IndexTailEncoder *work) {
    size_t bytes = 0;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        EncodedIndexTail *tail = &work->tables[table];
        if (!tail->bytes) continue;
        SparseDiff *diff = &native_shared->tables[table];
        SPARSE_REQUIRE(diff->worker_len > sparse_before[table].array.len &&
                       !diff->indexed_tail && !diff->shared_bytes);
        diff->indexed_tail = true;
        diff->index_data = sparse_copy(tail->bytes, tail->size);
        diff->index_rows = tail->records;
        bytes += tail->size;
        free(tail->bytes);
    }
    fprintf(stderr, "LIVE_BODY_INDEX_ENCODE %zu\n", bytes);
}
