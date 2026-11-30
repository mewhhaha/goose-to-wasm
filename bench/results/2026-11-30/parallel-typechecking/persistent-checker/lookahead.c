/* A child evaluates a real future callee from a recent ordered checkpoint.
 * The coordinator keeps advancing. Inspect the child's dependency footprint
 * at demand time and use the ordinary coordinator result. */

enum { LOOK_COLS = 8, LOOK_MAX_BODIES = 32768 };
typedef struct {
    uint64_t began, ended;
    int64_t caller, flag_bits;
    int64_t before[LOOK_COLS], growth[LOOK_COLS];
    int32_t body_tokens[LOOK_MAX_BODIES];
} LookWork;

static struct {
    int64_t start, demand, callee;
    int ready, enabled;
    pid_t pid;
    LookWork *result;
    LookWork predecessor, serial;
} look_state;

static int64_t look_len(GRef ref) {
    GArray array;
    memcpy(&array, g_address(ref), sizeof array);
    return array.len;
}

static void look_lengths(DeltaProgram *p, DeltaChecker *c, int64_t lengths[LOOK_COLS]) {
    /* Nodes, types, symbols, diagnostics, specializations, scopes, body
     * entries and effects. The shell validates the native field mapping
     * against the emitted layout before building this experiment. */
    lengths[0] = look_len(p->f4);
    lengths[1] = look_len(p->f5);
    lengths[2] = look_len(p->f11);
    lengths[3] = look_len(p->f12);
    lengths[4] = look_len(c->f46);
    lengths[5] = look_len(c->f11);
    lengths[6] = look_len(c->f52);
    lengths[7] = look_len(c->f17);
}

static g_t17 look_node(DeltaProgram *p, int64_t target) {
    GArray array;
    memcpy(&array, g_address(p->f4), sizeof array);
    if (target < 0 || target >= array.len || array.region->width != sizeof(g_t17))
        return (g_t17){0};
    g_t17 result;
    memcpy(&result, array.data + (size_t)target * sizeof result, sizeof result);
    return result;
}

static void look_check(int64_t base, GRef p, GRef c, int64_t target, LeaseCheck check,
                       LookWork *work) {
    DeltaProgram *program = (DeltaProgram *)g_address(p);
    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    work->caller = checker->f74;
    look_lengths(program, checker, work->before);
    work->began = delta_ns();
    check(base, p, c, target);
    work->ended = delta_ns();
    work->flag_bits = look_node(program, target).f1;
    look_lengths(program, checker, work->growth);
    for (int i = 0; i < LOOK_COLS; ++i) work->growth[i] -= work->before[i];

    GArray frames;
    memcpy(&frames, g_address(checker->f52), sizeof frames);
    int64_t added = work->growth[6];
    if (added < 0 || added > LOOK_MAX_BODIES ||
        (added && frames.region->width != (int64_t)(2 * sizeof(int64_t)))) abort();
    for (int64_t i = 0; i < added; ++i) {
        int64_t function;
        memcpy(&function, frames.data + (size_t)(work->before[6] + i) * (size_t)frames.region->width,
               sizeof function);
        work->body_tokens[i] = look_node(program, function).f3;
    }
}

static void look_print(const char *name, const LookWork *work) {
    fprintf(stderr, "LOOK_%s %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64,
            name, work->began, work->ended, work->caller, work->flag_bits);
    for (int i = 0; i < LOOK_COLS; ++i) fprintf(stderr, " %" PRId64, work->before[i]);
    for (int i = 0; i < LOOK_COLS; ++i) fprintf(stderr, " %" PRId64, work->growth[i]);
    putc('\n', stderr);
    fprintf(stderr, "LOOK_BODIES %s", name);
    for (int64_t i = 0; i < work->growth[6]; ++i) fprintf(stderr, " %" PRId32, work->body_tokens[i]);
    putc('\n', stderr);
}

static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,
                         LeaseCheck check) {
    if (!look_state.ready) {
        const char *value = getenv("GOOSE_LEASE_LOOKAHEAD");
        look_state.ready = 1;
        if (value && sscanf(value, "%" SCNd64 ":%" SCNd64 ":%" SCNd64,
                            &look_state.start, &look_state.demand, &look_state.callee) == 3)
            look_state.enabled = 1;
    }
    if (!look_state.enabled) return 0;
    if (node == look_state.start) {
        g_t17 entry = look_node((DeltaProgram *)g_address(p), look_state.callee);
        if (entry.f2 != 3 || (entry.f1 & 384) != 0 || entry.f8 < 0) {
            fputs("LOOK_UNAVAILABLE\n", stderr);
            look_state.enabled = 0;
            return 0;
        }
        look_state.start = -1;
        void *memory = mmap(NULL, sizeof(LookWork), PROT_READ | PROT_WRITE,
                            MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        if (memory == MAP_FAILED) abort();
        look_state.result = memory;
        g_cpool_shutdown();
        look_state.pid = fork();
        if (look_state.pid < 0) abort();
        if (look_state.pid == 0) {
            delta_child = 1;
            look_check(base, p, c, look_state.callee, check, look_state.result);
            _exit(0);
        }
        look_check(base, p, c, target, check, &look_state.predecessor);
        return -1;
    }
    if (node == look_state.demand && look_state.pid > 0) {
        if (target != look_state.callee) abort();
        look_check(base, p, c, target, check, &look_state.serial);
        int status;
        pid_t got;
        do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
        if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
        look_print("PREDECESSOR", &look_state.predecessor);
        look_print("EARLY", look_state.result);
        look_print("SERIAL", &look_state.serial);
        munmap(look_state.result, sizeof(LookWork));
        look_state.enabled = 0;
        return -1;
    }
    return 0;
}
