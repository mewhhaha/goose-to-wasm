/* A worker and an ordered checker run on private images from the same
   cut. Packet timing and identity are observed without adopting rows. */
#define ENGINE_EVENTS 12000
typedef struct {
    int64_t fn, token;
    int32_t depth;
    uint64_t start, finish, key, key2;
} EngineEvent;

typedef struct {
    uint64_t start, finish, keyed, user_us, system_us;
    int64_t diagnostics, warnings, frames, initial_specs, final_specs;
    size_t entries;
    EngineEvent events[ENGINE_EVENTS];
} EngineTape;

typedef struct {
    int64_t lengths[O_COUNT];
    uint64_t launch, launched, demand, returned;
    EngineTape tape[2];
} EngineJoin;

static EngineJoin *engine_join;
static pid_t engine_pid;
static int64_t engine_cut = -1, engine_target = -1;
static bool engine_configured, engine_signature, engine_trace, engine_done, engine_split;
static bool engine_after_body;
static int engine_side, engine_depth;
enum { ENGINE_COLS = LOOK_COLS + 2 };
static int64_t engine_before[ENGINE_COLS];

static void engine_configure(void) {
    if (engine_configured) return;
    engine_configured = true;
    const char *option = getenv("GOOSE_ENGINE_LANE");
    if (!option) return;
    char *end;
    engine_split = *option == 'p';
    if (engine_split) ++option;
    engine_signature = *option == 's';
    engine_after_body = *option == 'r';
    if (engine_signature || engine_after_body) ++option;
    engine_cut = strtoll(option, &end, 10);
    SPARSE_REQUIRE(end != option && *end == ':' && engine_cut >= 0);
    option = end + 1;
    engine_target = strtoll(option, &end, 10);
    SPARSE_REQUIRE(end != option && *end == 0 && engine_target >= 0);
    engine_trace = getenv("GOOSE_ENGINE_LANE_TRACE") != NULL;
}

static uint64_t engine_clock_us(struct timeval value) {
    return (uint64_t)value.tv_sec * 1000000 + (uint64_t)value.tv_usec;
}

static void engine_build_keys(GRef p, GRef c, EngineTape *tape) {
    if (engine_trace) {
        structural_instance_keys = true;
        const OwnerView view = sibling_owner_view(p, c);
        size_t room = view.specializations.len + view.operations.len + 1;
        BodyKey *keys = calloc(room, sizeof *keys);
        SPARSE_REQUIRE(keys);
        const size_t count = owner_keys(&view, engine_join->lengths, keys);
        for (size_t i = 0; i < tape->entries; ++i) {
            EngineEvent *event = &tape->events[i];
            const OwnerKey *key = find_owner_key(keys, count, event->fn);
            if (!key || !key->valid) continue;
            uint64_t h1 = 14695981039346656037ull, h2 = 0x9e3779b97f4a7c15ull;
            for (size_t j = 0; j < key->count; ++j) {
                h1 = (h1 ^ (uint64_t)key->word[j]) * 1099511628211ull;
                h2 ^= (uint64_t)key->word[j] + 0x9e3779b97f4a7c15ull + (h2 << 6) + (h2 >> 2);
            }
            event->key = h1;
            event->key2 = h2;
        }
        free(keys);
    }
    tape->keyed = delta_ns();
}

static void engine_log_tape(int side) {
    EngineTape *tape = &engine_join->tape[side];
    fprintf(stderr, "LIVE_ENGINE_LANE_TAPE %d %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64
                    " %" PRIu64 " %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %zu\n",
            side, tape->start, tape->finish, tape->keyed, tape->user_us, tape->system_us,
            tape->diagnostics, tape->warnings, tape->frames, tape->initial_specs, tape->final_specs,
            tape->entries);
    if (!engine_trace) return;
    for (size_t i = 0; i < tape->entries; ++i) {
        const EngineEvent *event = &tape->events[i];
        fprintf(stderr, "LIVE_ENGINE_LANE_BODY %d %zu %d %" PRId64 " %" PRId64
                        " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                side, i, event->depth, event->fn, event->token, event->start, event->finish,
                event->key, event->key2);
    }
}

static void engine_lane_reap(void) {
    if (engine_pid > 0) {
        int status;
        pid_t got;
        do { got = waitpid(engine_pid, &status, 0); } while (got < 0 && errno == EINTR);
        SPARSE_REQUIRE(got == engine_pid);
        engine_pid = 0;
        fprintf(stderr, "LIVE_ENGINE_LANE_EXIT %d %d\n",
                WIFEXITED(status) ? WEXITSTATUS(status) : -1,
                WIFSIGNALED(status) ? WTERMSIG(status) : 0);
    }
}

static void engine_snapshot(GRef p, GRef c, int64_t lengths[ENGINE_COLS]) {
    look_lengths((DeltaProgram *)g_address(p), (DeltaChecker *)g_address(c), lengths);
    lengths[8] = owner_table(p, c, T_P_diagnostics).len;
    lengths[9] = owner_table(p, c, T_P_warnings).len;
}

static void engine_lane_run_body(int64_t base, GRef p, GRef c, int64_t fn) {
    if (!engine_trace) {
        engine_ordered_body(base, p, c, fn);
        return;
    }
    const g_t17 syntax = look_node((DeltaProgram *)g_address(p), fn);
    if ((syntax.f1 & 256) || syntax.f8 < 0) {
        engine_ordered_body(base, p, c, fn);
        return;
    }
    EngineTape *tape = &engine_join->tape[engine_side];
    SPARSE_REQUIRE(tape->entries < ENGINE_EVENTS);
    EngineEvent *entry = &tape->events[tape->entries++];
    *entry = (EngineEvent){.fn = fn, .token = syntax.f3, .depth = engine_depth++, .start = delta_ns()};
    engine_ordered_body(base, p, c, fn);
    entry->finish = delta_ns();
    --engine_depth;
}

static void engine_split_pages(GRef p, GRef c) {
    if (!engine_split) return;
    const size_t page = (size_t)sysconf(_SC_PAGESIZE), huge = 2u << 20;
    SPARSE_REQUIRE(page && page < huge && huge % page == 0);
    uint64_t began = delta_ns();
    size_t selected = 0, failures = 0;
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        const OwnerRows rows = owner_table(p, c, i);
        const size_t bytes = (size_t)rows.len * (size_t)rows.width;
        if (bytes < huge) continue;
        const uintptr_t base = (uintptr_t)rows.data;
        const uintptr_t first = (base + page - 1) & ~(uintptr_t)(page - 1);
        const uintptr_t end = (base + bytes) & ~(uintptr_t)(page - 1);
        if (madvise((void *)first, end - first, MADV_NOHUGEPAGE)) ++failures;
        for (uintptr_t at = first; at < end;) {
            if (mprotect((void *)at, page, PROT_READ) == 0) {
                if (mprotect((void *)at, page, PROT_READ | PROT_WRITE) != 0) _exit(8);
                ++selected;
            } else ++failures;
            at += huge - at % huge;
        }
    }
    fprintf(stderr, "LIVE_ENGINE_LANE_SPLIT %zu %zu %" PRIu64 "\n",
            selected, failures, delta_ns() - began);
}

static void engine_lane_check_worker(int64_t base, GRef p, GRef c) {
    delta_child = 1;
    engine_side = 1;
    engine_split_pages(p, c);
    EngineTape *tape = &engine_join->tape[1];
    struct rusage usage;
    SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &usage) == 0);
    uint64_t user = engine_clock_us(usage.ru_utime), system = engine_clock_us(usage.ru_stime);
    int64_t before[ENGINE_COLS], after[ENGINE_COLS];
    engine_snapshot(p, c, before);
    tape->initial_specs = resume_spec_count(p, c);
    tape->start = delta_ns();
    g_fn145270(base, p, c, engine_target);
    tape->finish = delta_ns();
    SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &usage) == 0);
    tape->user_us = engine_clock_us(usage.ru_utime) - user;
    tape->system_us = engine_clock_us(usage.ru_stime) - system;
    engine_snapshot(p, c, after);
    tape->final_specs = resume_spec_count(p, c);
    tape->frames = after[6] - before[6];
    tape->diagnostics = after[8] - before[8];
    tape->warnings = after[9] - before[9];
    engine_build_keys(p, c, tape);
    _exit(0);
}

static void engine_launch(int64_t base, GRef p, GRef c) {
    if (engine_done || engine_join || delta_child || lease_active || owned_side >= 0 ||
        gs_contain || g_transfer_pending || g_return_top) return;
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    if (engine_target >= owner_table(p, c, T_P_nodes).len) return;
    if (look_node((DeltaProgram *)program, engine_target).f1 & 256) return;
    engine_join = mmap(NULL, sizeof *engine_join, PROT_READ | PROT_WRITE,
                       MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (engine_join == MAP_FAILED) {
        engine_join = NULL;
        return;
    }
    engine_join->launch = delta_ns();
    owner_lengths(p, c, engine_join->lengths);
    g_cpool_shutdown();
    engine_pid = fork();
    if (engine_pid == 0) engine_lane_check_worker(base, p, c);
    if (engine_pid < 0) {
        munmap(engine_join, sizeof *engine_join);
        engine_join = NULL;
        engine_pid = 0;
        return;
    }
    engine_join->launched = delta_ns();
    SPARSE_REQUIRE(atexit(engine_lane_reap) == 0);
    fprintf(stderr, "LIVE_ENGINE_LANE_BASE %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 "\n", engine_cut, engine_target,
            engine_join->lengths[O_NODES], engine_join->lengths[O_TOKENS], engine_join->lengths[O_SPECS]);
}

static void engine_signature_cut(int64_t base, GRef p, GRef c, int64_t fn) {
    engine_configure();
    if (engine_signature && fn == engine_cut)
        engine_launch(base, p, c);
}

static bool engine_lane_check(int64_t base, GRef p, GRef c, int64_t fn) {
    engine_configure();
    if (!engine_signature && fn == engine_cut && !engine_join && !engine_done) {
        if (engine_after_body) {
            engine_ordered_body(base, p, c, fn);
            engine_launch(base, p, c);
            return true;
        }
        engine_launch(base, p, c);
    }
    if (!engine_join || engine_done || fn < 0) return false;
    bool demand = !engine_side && fn == engine_target && !engine_join->demand;
    if (demand) {
        engine_snapshot(p, c, engine_before);
        engine_join->tape[0].initial_specs = resume_spec_count(p, c);
        engine_join->demand = delta_ns();
    }
    engine_lane_run_body(base, p, c, fn);
    if (demand) {
        engine_join->returned = delta_ns();
        EngineTape *tape = &engine_join->tape[0];
        tape->start = engine_join->demand;
        tape->finish = engine_join->returned;
        int64_t after[ENGINE_COLS];
        engine_snapshot(p, c, after);
        tape->frames = after[6] - engine_before[6];
        tape->diagnostics = after[8] - engine_before[8];
        tape->warnings = after[9] - engine_before[9];
        tape->final_specs = resume_spec_count(p, c);
        engine_build_keys(p, c, tape);
        engine_lane_reap();
        fprintf(stderr, "LIVE_ENGINE_LANE_WINDOW %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                engine_join->launch, engine_join->launched, engine_join->demand, engine_join->returned);
        engine_log_tape(0);
        engine_log_tape(1);
        engine_done = true;
    }
    if (engine_join && engine_done && !engine_depth) {
        SPARSE_REQUIRE(munmap(engine_join, sizeof *engine_join) == 0);
        engine_join = NULL;
    }
    return true;
}
