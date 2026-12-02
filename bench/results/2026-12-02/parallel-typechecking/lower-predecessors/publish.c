/* The old plan format reserves -2 for fill blocks in this probe. Check
 * their whole encoding before the coordinator adopts any worker rows. */
static bool transfer_preflight(GRef p, GRef c, int64_t fn) {
    const uint64_t began = delta_ns();
    if (!transfer_scalars(p, c, &active_transfer->plan->ordered, false)) {
        transfer_log("pre-scalar", fn, 0);
        return false;
    }
    const TransferBlock *blocks = active_transfer->outputs;
    const int64_t count = active_transfer->plan->output_count;
    if (!transfer_validate(p, c, blocks, count, false)) return false;
    for (int64_t i = 0; i < count; ++i) {
        const TransferBlock *row = &blocks[i];
        if (row->source != -2) continue;
        const size_t width = (size_t)row->width;
        const uint8_t *base = transfer_bytes(row->after_offset, width + 8);
        const int64_t exceptions = cell64(base, width);
        if (row->grow_to < 0 || exceptions < 0 || exceptions > row->count) return false;
        const uint8_t *values = transfer_bytes(row->after_offset + (int64_t)width + 8,
                                               (size_t)exceptions * (8 + width));
        int64_t previous = -1;
        for (int64_t j = 0; j < exceptions; ++j, values += 8 + width) {
            const int64_t index = cell64(values, 0);
            if (index <= previous || index >= row->count) return false;
            previous = index;
        }
    }
    transfer_log("preflight", fn, delta_ns() - began);
    return true;
}

static void transfer_fill(const TransferBlock *row, uint8_t *dest) {
    const size_t width = (size_t)row->width;
    const uint8_t *base = transfer_bytes(row->after_offset, width + 8);
    const int64_t exceptions = cell64(base, width);
    const uint8_t *values = transfer_bytes(row->after_offset + (int64_t)width + 8,
                                           (size_t)exceptions * (8 + width));
    bool uniform = true;
    for (size_t i = 1; i < width && uniform; ++i) uniform = base[i] == base[0];
    const size_t bytes = transfer_block_bytes(row);
    if (uniform) {
        memset(dest, base[0], bytes);
    } else {
        memcpy(dest, base, width);
        for (size_t filled = width; filled < bytes;) {
            const size_t remaining = bytes - filled;
            const size_t count = filled < remaining ? filled : remaining;
            memcpy(dest + filled, dest, count);
            filled += count;
        }
    }
    for (int64_t j = 0; j < exceptions; ++j, values += 8 + width) {
        const int64_t index = cell64(values, 0);
        memcpy(dest + (size_t)index * width, values + 8, width);
    }
}

typedef struct {
    uint8_t *const *tables;
    int64_t start, finish;
} TransferWriter;

static void transfer_xor(uint8_t *restrict dest, const uint8_t *restrict live,
                         const uint8_t *restrict patch, size_t bytes) {
    for (size_t i = 0; i < bytes; ++i) dest[i] = live[i] ^ patch[i];
}

static void *transfer_write_range(void *argument) {
    const TransferWriter *writer = argument;
    for (int64_t i = writer->start; i < writer->finish; ++i) {
        const TransferBlock *row = &active_transfer->outputs[i];
        uint8_t *dest = writer->tables[row->table] + row->row * row->width;
        if (row->source == -2) {
            transfer_fill(row, dest);
            continue;
        }
        const size_t bytes = transfer_block_bytes(row);
        const uint8_t *patch = transfer_bytes(row->after_offset, bytes);
        if (row->source < 0) {
            memcpy(dest, patch, bytes);
        } else {
            SPARSE_REQUIRE(row->source < active_transfer->plan->input_count);
            const TransferBlock *source = &active_transfer->inputs[row->source];
            SPARSE_REQUIRE(transfer_block_bytes(source) == bytes);
            transfer_xor(dest, active_transfer->receipt->bytes + source->source, patch, bytes);
        }
    }
    return NULL;
}

static bool transfer_parallel_apply(GRef p, GRef c) {
    const uint64_t began = delta_ns();
    const int64_t jobs = ((const DeltaProgram *)g_address(p))->P_jobs;
    if (jobs <= 1) return false;
    uint8_t *tables[DELTA_TABLES] = {0};
    int64_t ends[DELTA_TABLES] = {0};
    GRef refs[DELTA_TABLES] = {0};
    size_t lengths[DELTA_TABLES];
    const TransferBlock *growth[DELTA_TABLES] = {0};
    const int64_t count = active_transfer->plan->output_count;
    size_t total = 0;
    int64_t last_table = -1;
    for (int64_t i = 0; i < count; ++i) {
        const TransferBlock *row = &active_transfer->outputs[i];
        total += transfer_block_bytes(row);
        if (row->table != last_table) {
            last_table = row->table;
            if (refs[last_table]) return false;
            const OwnerRows existing = owner_table(p, c, (int)last_table);
            tables[last_table] = (uint8_t *)existing.data;
            refs[last_table] = delta_ref(g_address(p), g_address(c), (size_t)last_table);
            lengths[last_table] = (size_t)existing.len * (size_t)existing.width;
        }
        if (row->grow_to >= 0) {
            if (growth[last_table]) return false;
            growth[last_table] = row;
        }
        const int64_t first = row->row * row->width;
        if (first < ends[last_table]) return false;
        ends[last_table] = first + row->count * row->width;
    }
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        if (!refs[i]) continue;
        const uintptr_t start = (uintptr_t)tables[i];
        for (size_t j = i + 1; j < DELTA_TABLES; ++j) {
            if (!refs[j]) continue;
            const uintptr_t other = (uintptr_t)tables[j];
            if (refs[i] == refs[j] || (lengths[i] && lengths[j] &&
                start < other + lengths[j] && other < start + lengths[i])) return false;
        }
    }
    for (size_t i = 0; i < DELTA_TABLES; ++i)
        if (growth[i]) tables[i] = replay_grow(refs[i], growth[i]->width, growth[i]->grow_to);
    enum { MAX_LANES = 4 };
    const size_t lanes = jobs >= MAX_LANES ? MAX_LANES : (size_t)jobs;
    TransferWriter ranges[MAX_LANES];
    size_t num = 0, bytes = 0;
    int64_t begin = 0;
    for (int64_t i = 0; lanes > 1 && i + 1 < count && num + 1 < lanes; ++i) {
        bytes += transfer_block_bytes(&active_transfer->outputs[i]);
        if (bytes < total * (num + 1) / lanes) continue;
        ranges[num++] = (TransferWriter){tables, begin, i + 1};
        begin = i + 1;
    }
    ranges[num] = (TransferWriter){tables, begin, count};
    pthread_t workers[MAX_LANES - 1];
    bool started[MAX_LANES - 1];
    for (size_t i = 0; i < num; ++i) started[i] = pthread_create(&workers[i], NULL, transfer_write_range, &ranges[i]) == 0;
    transfer_write_range(&ranges[num]);
    for (size_t i = 0; i < num; ++i) {
        if (started[i]) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
        else transfer_write_range(&ranges[i]);
    }
    transfer_log("apply-lanes", (int64_t)num + 1, delta_ns() - began);
    return true;
}
