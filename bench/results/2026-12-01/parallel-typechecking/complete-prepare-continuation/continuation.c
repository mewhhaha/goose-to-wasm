enum { CONTINUE_DEMAND = 1035240, CONTINUE_TARGET = 1028544 };
enum { CONTINUE_ROOT_CAPACITY = 128 };

typedef struct {
    size_t count;
    int32_t rows[CONTINUE_ROOT_CAPACITY][2];
} ContinuedRootList;

typedef struct {
    ContinuedRootList roots[2][2];  // Entry/exit and the two shared source symbols.
    int64_t lengths[2][O_COUNT];
    uint64_t complete_pack_end;
    size_t bodies, earlier_bodies;
} ContinuedCheck;

static const int32_t continued_symbols[2] = {4817, 3312};
static ContinuedCheck *continued_check;
static OwnedHandoff *continued_owners;
static SparseExchange *continued_packet;
static int continued_signal[2], continued_owner_signal[2];
static pid_t continued_pid;

static void continue_close(int *fd) {
    if (*fd >= 0) SPARSE_REQUIRE(close(*fd) == 0);
    *fd = -1;
}

static int continue_reap(void) {
    int status = 0;
    if (continued_pid > 0) {
        pid_t got;
        do { got = waitpid(continued_pid, &status, 0); } while (got < 0 && errno == EINTR);
        SPARSE_REQUIRE(got == continued_pid);
        continued_pid = 0;
    }
    return status;
}

static void continue_dispose(void) {
    continue_reap();
    if (!continued_check) return;
    for (size_t end = 0; end < 2; ++end) {
        continue_close(&continued_signal[end]);
        continue_close(&continued_owner_signal[end]);
    }
    SPARSE_REQUIRE(munmap(continued_check, sizeof *continued_check) == 0);
    SPARSE_REQUIRE(munmap(continued_owners, sizeof *continued_owners) == 0);
    SPARSE_REQUIRE(munmap(continued_packet, sizeof *continued_packet) == 0);
    continued_check = NULL;
}

static void continue_setup(GRef p) {
    if (!getenv("GOOSE_NATIVE_CONTINUE_PREPARE")) return;
    SPARSE_REQUIRE(independent_complete && !prelude_only && !ordered_prelude_mode &&
                   stream_target == 1037136 && install_mode == 2 && !prepare_root_mode &&
                   !getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE"));
    DeltaProgram *program = (DeltaProgram *)g_address(p);
    SPARSE_REQUIRE(CONTINUE_TARGET < look_len(program->f4));
    g_t17 target = look_node(program, CONTINUE_TARGET);
    SPARSE_REQUIRE(target.f2 == 3 && !(target.f1 & 384) && target.f8 >= 0);
    continued_check = stream_mapping(sizeof *continued_check);
    continued_owners = stream_mapping(sizeof *continued_owners);
    continued_packet = stream_mapping(sizeof *continued_packet);
    SPARSE_REQUIRE(pipe2(continued_signal, O_CLOEXEC) == 0 &&
                   pipe2(continued_owner_signal, O_CLOEXEC) == 0 &&
                   atexit(continue_dispose) == 0);
}

static void continue_capture(GRef p, GRef c, ContinuedCheck *record, size_t phase) {
    OwnerRows roots = prepare_roots(c);
    owner_lengths(p, c, record->lengths[phase]);
    for (size_t i = 0; i < sizeof continued_symbols / sizeof *continued_symbols; ++i) {
        ContinuedRootList *list = &record->roots[phase][i];
        int64_t at = prepare_root_head(c, -10 - continued_symbols[i]);
        list->count = 0;
        while (at >= 0) {
            SPARSE_REQUIRE(at < roots.len && list->count < CONTINUE_ROOT_CAPACITY);
            const uint8_t *row = owner_row(roots, at, 16);
            list->rows[list->count][0] = cell32(row, 4);
            list->rows[list->count++][1] = cell32(row, 8);
            int32_t next = cell32(row, 12);
            SPARSE_REQUIRE(next < at);
            at = next;
        }
    }
}

static size_t continued_body_count(const OwnedTape *tape, int32_t first) {
    size_t result = 0;
    for (int32_t i = first; i < tape->count; ++i)
        result += tape->events[i].category == 1;
    return result;
}

static void continue_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {
    if (!continued_check) return;
    // The complete receipt uses copied rows, leaving its published data
    // immutable while this worker keeps mutating its private arrays.
    SPARSE_REQUIRE(!append_table_count && !freeze_appends && owned_side == WORKER);
    continued_check->complete_pack_end = native_shared->pack_end;
    const OwnedTape *previous = &owned->side[WORKER];
    OwnedTape *next = &continued_owners->side[WORKER];
    SPARSE_REQUIRE(!previous->depth && previous->count >= 0);
    next->count = previous->count;
    next->expansion_count = previous->expansion_count;
    next->expansion_start = previous->expansion_count;
    memcpy(next->events, previous->events, (size_t)next->count * sizeof *next->events);
    memcpy(next->expansion_clones, previous->expansion_clones,
           next->expansion_count * sizeof *next->expansion_clones);
    memcpy(continued_owners->base, owned->base, sizeof owned->base);
    continued_owners->sites = owned->sites;
    memcpy(continued_owners->site, owned->site, owned->sites * sizeof *owned->site);
    continued_check->earlier_bodies = continued_body_count(previous, 0);
    int32_t first = next->count;

    continued_packet->launch = native_shared->launch;
    continued_packet->protection_start = native_shared->protection_start;
    SPARSE_REQUIRE(munmap(native_shared, sizeof *native_shared) == 0 &&
                   munmap(owned, sizeof *owned) == 0);
    native_shared = continued_packet;
    owned = continued_owners;
    memcpy(native_signals, continued_signal, sizeof native_signals);
    memcpy(owned_fd, continued_owner_signal, sizeof owned_fd);
    worker_owners_sent = false;
    stream_stage = 2;

    // Keep the launch preimages and the private checker from complete.
    // The continuing packet is cumulative and has its own backing.
    continue_capture(p, c, continued_check, 0);
    LookWork work = {0};
    native_shared->work_start = delta_ns();
    look_check(base, p, c, CONTINUE_TARGET, check, &work);
    SPARSE_REQUIRE(work.flag_bits & 256);
    continue_capture(p, c, continued_check, 1);
    continued_check->bodies = continued_body_count(next, first);
    native_finish(p, c);
    finish_worker_owners(p, c);
}

static bool continue_read(int fd, uint8_t value) {
    uint8_t marker = 0;
    ssize_t n;
    do { n = read(fd, &marker, 1); } while (n < 0 && errno == EINTR);
    return n == 1 && marker == value;
}

static void compare_continued_root(const ContinuedRootList *worker,
                                   const ContinuedRootList *ordered,
                                   size_t phase, size_t symbol) {
    size_t same = 0;
    while (same < worker->count && same < ordered->count &&
           !memcmp(worker->rows[same], ordered->rows[same], sizeof worker->rows[0]))
        ++same;
    fprintf(stderr, "LIVE_CONTINUE_ROOTS %zu %d %zu %zu %zu %d %d\n",
            phase, continued_symbols[symbol], worker->count, ordered->count, same,
            same < worker->count ? worker->rows[same][0] : -1,
            same < ordered->count ? ordered->rows[same][0] : -1);
}

static int64_t continue_audit(int64_t base, GRef p, GRef c, LeaseCheck check) {
    uint64_t demand = delta_ns();
    ContinuedCheck ordered = {0};
    continue_capture(p, c, &ordered, 0);
    struct pollfd signal = {continued_signal[0], POLLIN, 0};
    int ready;
    do { ready = poll(&signal, 1, 0); } while (ready < 0 && errno == EINTR);
    SPARSE_REQUIRE(ready >= 0);

    uint64_t ordered_started = delta_ns();
    check(base, p, c, CONTINUE_TARGET);
    uint64_t ordered_done = delta_ns();
    continue_capture(p, c, &ordered, 1);
    int status = continue_reap();
    if (!WIFEXITED(status) || WEXITSTATUS(status) ||
        !continue_read(continued_owner_signal[0], 'W') || !continue_read(continued_signal[0], 1)) {
        fprintf(stderr, "LIVE_CONTINUE_REJECT %d\n", status);
        continue_dispose();
        return -1;
    }
    fprintf(stderr, "LIVE_CONTINUE_READY %" PRId64 " %" PRIu64 " %" PRIu64
                    " %" PRIu64 " %" PRIu64 " %zu %zu %zu %d\n",
            (int64_t)continued_packet->pack_end - (int64_t)demand,
            continued_packet->work_end - continued_packet->work_start,
            continued_packet->work_start - continued_check->complete_pack_end,
            continued_packet->pack_end - continued_packet->work_end,
            ordered_done - ordered_started,
            continued_packet->bytes - continued_packet->pack_gap,
            continued_check->earlier_bodies, continued_check->bodies, (signal.revents & POLLIN) != 0);

    for (size_t phase = 0; phase < 2; ++phase)
        for (size_t symbol = 0; symbol < sizeof continued_symbols / sizeof *continued_symbols; ++symbol)
            compare_continued_root(&continued_check->roots[phase][symbol],
                                   &ordered.roots[phase][symbol], phase, symbol);
    for (size_t domain = 0; domain < O_COUNT; ++domain)
        fprintf(stderr, "LIVE_CONTINUE_GROWTH %zu %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                domain, continued_check->lengths[0][domain], continued_check->lengths[1][domain],
                ordered.lengths[0][domain], ordered.lengths[1][domain]);
    continue_dispose();
    return -1;
}
