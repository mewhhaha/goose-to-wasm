enum { PREFIX_LENGTH = 38, COPY_LENGTH = 3 };
typedef struct {
    sem_t init_ready, copy_ready, prefix_ready;
    uint64_t donor_start, copy_published, prefix_published;
    int32_t copy[COPY_LENGTH][2], prefix[PREFIX_LENGTH];
} PrepareInputs;

static PrepareInputs *prepare_inputs;
static bool prepare_donor;
static int32_t donor_prefix_base;

static void wait_prepare_input(sem_t *ready) {
    struct timespec deadline;
    SPARSE_REQUIRE(clock_gettime(CLOCK_REALTIME, &deadline) == 0);
    deadline.tv_sec++;
    int status;
    do { status = sem_timedwait(ready, &deadline); } while (status < 0 && errno == EINTR);
    SPARSE_REQUIRE(status == 0);
}

static void record_prepare_input_wait(const char *input, sem_t *ready, const uint64_t *sent) {
    uint64_t demand = delta_ns();
    wait_prepare_input(ready);
    uint64_t arrived = delta_ns();
    fprintf(stderr, "LIVE_PREP_INPUT_WAIT %s %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
            input, demand, *sent, arrived);
}

static void publish_live_prepare_input(GRef c, int64_t value, int64_t head) {
    if (!prepare_donor || (value != -4827 && value != -3322)) return;
    if (value == -4827) {
        const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
        if (checker->C_function_node != 367838 || prepare_inputs->copy_published)
            return;
        OwnerRows rows = prepare_roots(c);
        int32_t entries[COPY_LENGTH][2];
        int64_t at = head;
        for (size_t i = COPY_LENGTH; i > 0; --i) {
            SPARSE_REQUIRE(at >= 0);
            const uint8_t *row = owner_row(rows, at, 16);
            SPARSE_REQUIRE(cell32(row, 0) == value);
            entries[i - 1][0] = cell32(row, 4);
            entries[i - 1][1] = cell32(row, 8);
            at = cell32(row, 12);
        }
        SPARSE_REQUIRE(at == -1);
        memcpy(prepare_inputs->copy, entries, sizeof entries);
        prepare_inputs->copy_published = delta_ns();
        SPARSE_REQUIRE(sem_post(&prepare_inputs->copy_ready) == 0);
        return;
    }

    OwnerRows rows = prepare_roots(c);
    int32_t entries[PREFIX_LENGTH];
    int64_t at = head;
    for (size_t i = PREFIX_LENGTH; i > 0; --i) {
        if (at == donor_prefix_base) return;
        SPARSE_REQUIRE(at > donor_prefix_base);
        const uint8_t *row = owner_row(rows, at, 16);
        SPARSE_REQUIRE(cell32(row, 0) == value && cell32(row, 8) == 1);
        entries[i - 1] = cell32(row, 4);
        SPARSE_REQUIRE(entries[i - 1] >= 0 && entries[i - 1] < owned->base[O_SYMBOLS]);
        at = cell32(row, 12);
    }
    SPARSE_REQUIRE(at == donor_prefix_base && prepare_inputs->copy_published);
    memcpy(prepare_inputs->prefix, entries, sizeof entries);
    prepare_inputs->prefix_published = delta_ns();
    SPARSE_REQUIRE(sem_post(&prepare_inputs->prefix_ready) == 0);
    _exit(0);
}
