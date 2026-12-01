/* This fixture deliberately pins both checker images to the captured
   Blot2 build. A packet describes live bytes plus the captured relocation. */
typedef struct {
    int64_t table, row, width, count, grow_from, grow_to;
    int64_t before_offset, after_offset, source;
} TransferBlock;

typedef struct {
    int64_t size, before, after;
} TransferScalar;

typedef struct {
    int64_t start[O_COUNT], finish[O_COUNT];
    TransferScalar program, checker;
} TransferBoundary;

typedef struct {
    int64_t magic, input_count, output_count, domains;
    TransferBoundary worker, ordered;
} TransferPlan;

typedef struct {
    uint64_t published;
    uint8_t bytes[];
} TransferReceipt;

static const TransferPlan *transfer_plan;
static const TransferBlock *transfer_inputs, *transfer_outputs;
static const uint8_t *transfer_data;
static size_t transfer_file_size, transfer_payload_size;
static TransferReceipt *transfer_receipt;
static bool transfer_sent, transfer_demanded, transfer_install;

static void transfer_log(const char *state, int64_t item, uint64_t elapsed) {
    fprintf(stderr, "LIVE_ENGINE_LANE_TRANSFER %s %d %" PRId64 " %" PRIu64 "\n",
            state, engine_side, item, elapsed);
}

static void transfer_configure(void) {
    const char *path = getenv("GOOSE_ENGINE_TRANSFER_PLAN");
    if (!path) return;
    const int fd = open(path, O_RDONLY | O_CLOEXEC);
    SPARSE_REQUIRE(fd >= 0);
    struct stat status;
    SPARSE_REQUIRE(fstat(fd, &status) == 0 && status.st_size >= (off_t)sizeof(TransferPlan));
    transfer_file_size = (size_t)status.st_size;
    transfer_plan = mmap(NULL, transfer_file_size, PROT_READ, MAP_PRIVATE, fd, 0);
    SPARSE_REQUIRE(transfer_plan != MAP_FAILED && close(fd) == 0);
    SPARSE_REQUIRE(transfer_plan->magic == INT64_C(0x474f4f5345504c31) &&
                   transfer_plan->domains == O_COUNT && transfer_plan->input_count > 0 &&
                   transfer_plan->input_count <= 16000 && transfer_plan->output_count > 0 &&
                   transfer_plan->output_count <= 16000);
    transfer_inputs = (const TransferBlock *)(transfer_plan + 1);
    const int64_t *bytes = (const int64_t *)(transfer_inputs + transfer_plan->input_count);
    transfer_outputs = (const TransferBlock *)(bytes + 1);
    transfer_data = (const uint8_t *)(transfer_outputs + transfer_plan->output_count);
    SPARSE_REQUIRE((size_t)(transfer_data - (const uint8_t *)transfer_plan) <= transfer_file_size &&
                   *bytes > 0 && *bytes < 8 * 1024 * 1024);
    transfer_payload_size = sizeof *transfer_receipt + (size_t)*bytes;
    transfer_receipt = mmap(NULL, transfer_payload_size, PROT_READ | PROT_WRITE,
                            MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(transfer_receipt != MAP_FAILED);
    transfer_install = getenv("GOOSE_ENGINE_TRANSFER_INSTALL") != NULL;
}

static void transfer_close(void) {
    if (!transfer_plan) return;
    SPARSE_REQUIRE(munmap(transfer_receipt, transfer_payload_size) == 0 &&
                   munmap((void *)transfer_plan, transfer_file_size) == 0);
    transfer_plan = NULL;
}

static const uint8_t *transfer_bytes(int64_t offset, size_t count) {
    const size_t size = transfer_file_size - (size_t)(transfer_data - (const uint8_t *)transfer_plan);
    SPARSE_REQUIRE(offset >= 0 && (size_t)offset <= size && count <= size - (size_t)offset);
    return transfer_data + offset;
}

static void transfer_zero_refs(uint8_t *program, uint8_t *checker) {
    for (size_t i = 0; i < DELTA_COUNT(delta_model); ++i)
        memset(program + delta_model[i], 0, sizeof(GRef));
    for (size_t i = 0; i < DELTA_COUNT(delta_checker); ++i)
        memset(checker + delta_checker[i], 0, sizeof(GRef));
}

static bool transfer_scalars(GRef p, GRef c, const TransferBoundary *boundary, bool finished) {
    uint8_t program[sizeof(DeltaProgram)], checker[sizeof(DeltaChecker)];
    SPARSE_REQUIRE(boundary->program.size == sizeof program && boundary->checker.size == sizeof checker);
    memcpy(program, g_address(p), sizeof program);
    memcpy(checker, g_address(c), sizeof checker);
    transfer_zero_refs(program, checker);
    const TransferScalar *a = &boundary->program, *b = &boundary->checker;
    return !memcmp(program, transfer_bytes(finished ? a->after : a->before, sizeof program), sizeof program) &&
           !memcmp(checker, transfer_bytes(finished ? b->after : b->before, sizeof checker), sizeof checker);
}

static bool transfer_lengths(GRef p, GRef c, const int64_t *expected) {
    int64_t current[O_COUNT];
    owner_lengths(p, c, current);
    return !memcmp(expected, current, sizeof current);
}

static size_t transfer_block_bytes(const TransferBlock *block) {
    SPARSE_REQUIRE(block->table >= 0 && block->table < DELTA_TABLES && block->row >= 0 &&
                   block->count > 0 && block->count < 2 * 1024 * 1024 &&
                   block->width > 0 && block->width <= SPARSE_WIDTH);
    return (size_t)block->width * (size_t)block->count;
}

static bool transfer_validate(GRef p, GRef c, const TransferBlock *blocks, int64_t count, bool finished) {
    int64_t table = -1;
    OwnerRows rows = {0};
    for (int64_t i = 0; i < count; ++i) {
        const TransferBlock *block = &blocks[i];
        const size_t bytes = transfer_block_bytes(block);
        const int64_t expected = finished ? block->grow_to : block->grow_from;
        if (block->table != table) {
            table = block->table;
            rows = owner_table(p, c, (int)table);
        }
        if ((rows.len && rows.width != block->width) || (expected >= 0 && rows.len != expected)) {
            transfer_log(finished ? "post-length" : "pre-length", i, 0);
            return false;
        }
        const int64_t offset = finished ? block->after_offset : block->before_offset;
        if (offset >= 0 && (block->row > rows.len || block->count > rows.len - block->row ||
            memcmp(owner_row(rows, block->row, rows.width), transfer_bytes(offset, bytes), bytes))) {
            transfer_log(finished ? "post-rows" : "pre-rows", i, 0);
            return false;
        }
    }
    return true;
}

static bool transfer_begin(GRef p, GRef c, int64_t fn) {
    if (!engine_side || !transfer_plan || transfer_sent || fn != 244625 ||
        !transfer_lengths(p, c, transfer_plan->worker.start)) return false;
    transfer_sent = true;
    if (!transfer_scalars(p, c, &transfer_plan->worker, false)) {
        transfer_log("pre-scalar", fn, 0);
        return false;
    }
    return transfer_validate(p, c, transfer_inputs, transfer_plan->input_count, false);
}

static void transfer_publish(GRef p, GRef c) {
    const uint64_t start = delta_ns();
    if (!transfer_lengths(p, c, transfer_plan->worker.finish) ||
        !transfer_scalars(p, c, &transfer_plan->worker, true)) {
        transfer_log("post-boundary", 244625, 0);
        return;
    }
    if (!transfer_validate(p, c, transfer_inputs, transfer_plan->input_count, true)) return;
    int64_t table = -1;
    OwnerRows rows = {0};
    for (int64_t i = 0; i < transfer_plan->input_count; ++i) {
        const TransferBlock *block = &transfer_inputs[i];
        const size_t bytes = transfer_block_bytes(block);
        if (block->table != table) {
            table = block->table;
            rows = owner_table(p, c, (int)table);
        }
        SPARSE_REQUIRE(block->source >= 0 && (size_t)block->source + bytes <= transfer_payload_size - sizeof *transfer_receipt);
        memcpy(transfer_receipt->bytes + block->source, owner_row(rows, block->row, rows.width), bytes);
    }
    const uint64_t finished = delta_ns();
    __atomic_store_n(&transfer_receipt->published, finished, __ATOMIC_RELEASE);
    transfer_log("publish", 244625, finished-start);
}

static void transfer_commit_scalar(uint8_t *object, const TransferScalar *image) {
    const size_t size = (size_t)image->size;
    const uint8_t *before = transfer_bytes(image->before, size);
    const uint8_t *after = transfer_bytes(image->after, size);
    for (size_t i = 0; i < size; ++i)
        if (before[i] != after[i]) object[i] = after[i];
}

static bool transfer_try_install(GRef p, GRef c, int64_t fn) {
    if (engine_side || !transfer_plan || transfer_demanded || fn != 244625 ||
        !transfer_lengths(p, c, transfer_plan->ordered.start)) return false;
    transfer_demanded = true;
    const uint64_t start = delta_ns();
    const uint64_t available = __atomic_load_n(&transfer_receipt->published, __ATOMIC_ACQUIRE);
    if (!available) {
        transfer_log("late", fn, 0);
        return false;
    }
    if (!transfer_scalars(p, c, &transfer_plan->ordered, false)) {
        transfer_log("pre-scalar", fn, 0);
        return false;
    }
    if (!transfer_validate(p, c, transfer_outputs, transfer_plan->output_count, false)) return false;
    transfer_log("ready", fn, start - available);
    if (!transfer_install) return false;
    int64_t table = -1;
    uint8_t *rows = NULL;
    for (int64_t i = 0; i < transfer_plan->output_count; ++i) {
        const TransferBlock *block = &transfer_outputs[i];
        const size_t bytes = transfer_block_bytes(block);
        if (table != block->table) {
            table = block->table;
            rows = (uint8_t *)owner_table(p, c, (int)table).data;
        }
        if (block->grow_to >= 0) {
            const GRef ref = delta_ref(g_address(p), g_address(c), (size_t)table);
            rows = replay_grow(ref, block->width, block->grow_to);
        }
        uint8_t *dest = rows + block->row * block->width;
        const uint8_t *patch = transfer_bytes(block->after_offset, bytes);
        if (block->source < 0) {
            memcpy(dest, patch, bytes);
        } else {
            SPARSE_REQUIRE(block->source < transfer_plan->input_count);
            const TransferBlock *source = &transfer_inputs[block->source];
            SPARSE_REQUIRE(transfer_block_bytes(source) == bytes);
            const uint8_t *live = transfer_receipt->bytes + source->source;
            for (size_t j = 0; j < bytes; ++j) dest[j] = live[j] ^ patch[j];
        }
    }
    transfer_commit_scalar(g_address(p), &transfer_plan->ordered.program);
    transfer_commit_scalar(g_address(c), &transfer_plan->ordered.checker);
    SPARSE_REQUIRE(transfer_lengths(p, c, transfer_plan->ordered.finish));
    transfer_log("installed", fn, delta_ns() - start);
    return true;
}
