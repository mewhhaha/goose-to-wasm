enum { PREPARE_ROOT_NONE, PREPARE_ROOT_RECEIPT, PREPARE_ROOT_EARLY };
static int prepare_root_mode;
static bool prepare_root_entered;
static int64_t prepare_root_previous;

typedef struct {
    sem_t ready;
    bool sent;
    int64_t ordered_row, worker_row;
    int32_t tail[2][2];
    uint64_t published, waited;
} PrepareReceipt;
static PrepareReceipt *prepare_receipt;

static OwnerRows prepare_roots(GRef c) {
    return owner_rows(delta_ref(NULL, g_address(c), T_C_roots));
}

static bool prepare_tail_matches(OwnerRows rows, int64_t at, const int32_t tail[2][2]) {
    for (size_t i = 0; i < 2; ++i) {
        if (at < 0 || at >= rows.len) return false;
        const uint8_t *row = owner_row(rows, at, 16);
        if (cell32(row, 0) != -4827 || cell32(row, 4) != tail[i][0] ||
            cell32(row, 8) != tail[i][1]) return false;
        at = cell32(row, 12);
    }
    return at == -1;
}

static void prepare_root_publish(GRef c, int64_t value, int64_t head) {
    if (!prepare_receipt || value != -4827 || stream_stage != 1 ||
        owned_side != PREDECESSOR || prepare_receipt->sent)
        return;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    if (checker->C_function_node != 367838) return;
    OwnerRows rows = prepare_roots(c);
    const uint8_t *root = owner_row(rows, head, 16);
    if (cell32(root, 0) != value || cell32(root, 4) != 3116 || cell32(root, 8) != 1)
        return;
    static const int32_t ordered_tail[2][2] = {{4765, 1}, {789, 0}};
    SPARSE_REQUIRE(prepare_tail_matches(rows, cell32(root, 12), ordered_tail));
    SPARSE_REQUIRE(owned->base[O_SYMBOLS] > 4817);
    memcpy(prepare_receipt->tail, ordered_tail, sizeof ordered_tail);
    prepare_receipt->ordered_row = head;
    prepare_receipt->published = delta_ns();
    prepare_receipt->sent = true;
    SPARSE_REQUIRE(sem_post(&prepare_receipt->ready) == 0);
}

static bool prepare_root_before(GRef c, int64_t fn) {
    if (prepare_root_mode == PREPARE_ROOT_NONE || prepare_root_entered ||
        owned_side != WORKER || stream_stage != 1 || fn != 362336)
        return false;
    prepare_root_entered = true;
    static const int32_t ordered_tail[2][2] = {{4765, 1}, {789, 0}};
    prepare_root_previous = prepare_root_head(c, -4827);
    SPARSE_REQUIRE(prepare_tail_matches(prepare_roots(c), prepare_root_previous, ordered_tail));
    if (prepare_root_mode == PREPARE_ROOT_EARLY)
        return true;

    struct timespec deadline;
    SPARSE_REQUIRE(clock_gettime(CLOCK_REALTIME, &deadline) == 0);
    deadline.tv_sec++;
    int status;
    uint64_t start = delta_ns();
    do { status = sem_timedwait(&prepare_receipt->ready, &deadline); }
    while (status < 0 && errno == EINTR);
    if (status < 0) _exit(80);
    prepare_receipt->waited = delta_ns() - start;
    SPARSE_REQUIRE(prepare_receipt->sent &&
                   prepare_tail_matches(prepare_roots(c), prepare_root_previous,
                                        prepare_receipt->tail));
    g_fn52267(0, c, -4827, 3116, 1);
    prepare_receipt->worker_row = prepare_root_head(c, -4827);
    fprintf(stderr, "LIVE_PREP_RECEIPT %" PRId64 " %" PRId64 " %" PRIu64 "\n",
            prepare_receipt->ordered_row, prepare_receipt->worker_row, prepare_receipt->waited);
    return false;
}

static void prepare_root_after(GRef c, uint64_t start) {
    OwnerRows rows = prepare_roots(c);
    int64_t head = prepare_root_head(c, -4827);
    const uint8_t *root = owner_row(rows, head, 16);
    SPARSE_REQUIRE(cell32(root, 0) == -4827 && cell32(root, 4) == 3116 &&
                   cell32(root, 8) == 1 && cell32(root, 12) == prepare_root_previous);
    fprintf(stderr, "LIVE_PREP_EARLY_ROOT %" PRId64 " %" PRIu64 "\n", head, delta_ns() - start);
}
