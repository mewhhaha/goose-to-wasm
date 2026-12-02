/* Check the lower subtree in one inherited private checker. */
enum {
    LOWER = 546908,
    LOWER_OWNED = 548125,
    ALL_BINDINGS = 539876,
    ALL_BODIES = 542932,
    FINISH = 545113,
    CHECK = 549756,
    EFFECT_HEADERS = 229338,
    COLLECT_HEADERS = 188378,
    VALIDATE_BODIES = 189882,
    FINISH_HOLES = 318174,
    CHECK_DIAGNOSTICS = 11944,
};

static bool lower_configured, lower_child, lower_trace, lower_attempted;
static int64_t lower_cut = -1;
static const char *lower_batch;
static pid_t lower_worker;

static void lower_configure(void) {
    lower_configured = true;
    const char *cut = getenv("GOOSE_LOWER_BATCH_AT");
    if (!cut) return;
    if (!strcmp(cut, "observe")) lower_cut = 0;
    if (!strcmp(cut, "effects")) lower_cut = EFFECT_HEADERS;
    if (!strcmp(cut, "headers")) lower_cut = COLLECT_HEADERS;
    if (!strcmp(cut, "validated")) lower_cut = VALIDATE_BODIES;
    if (!strcmp(cut, "holes")) lower_cut = FINISH_HOLES;
    if (!strcmp(cut, "diagnostics")) lower_cut = CHECK_DIAGNOSTICS;
    lower_trace = getenv("GOOSE_LOWER_BATCH_TRACE") != NULL;
    lower_batch = getenv("GOOSE_LOWER_BATCH");
}

static bool lower_body(int64_t function) {
    return function == LOWER || function == LOWER_OWNED || function == ALL_BINDINGS ||
        function == ALL_BODIES || function == FINISH || function == CHECK;
}

static LowerCheck lower_begin(int64_t base, GRef p, GRef c, int64_t function) {
    if (!lower_configured) lower_configure();
    if (lower_cut < 0 || (!lower_child && (first_delta_child || delta_child)) ||
        (function != lower_cut && !lower_body(function))) return (LowerCheck){0};
    return (LowerCheck){
        .program = p, .checker = c, .base = base, .function = function,
        .frames = owner_table(p, c, T_C_need_frames).len,
        .specs = owner_table(p, c, T_C_specializations).len,
        .types = owner_table(p, c, T_P_types).len,
        .effects = owner_table(p, c, T_C_effects).len,
        .nodes = owner_table(p, c, T_P_nodes).len,
        .symbols = owner_table(p, c, T_P_symbols).len,
        .warnings = owner_table(p, c, T_P_warnings).len,
        .errors = owner_table(p, c, T_P_diagnostics).len,
        .start = delta_ns(),
    };
}

static void lower_launch(const LowerCheck *cut) {
    lower_attempted = true;
    if (first_inherit_sparse || first_inherited_hole_count || first_launch_mirror_fd >= 0) {
        fputs("LOWER_UNAVAILABLE sparse-prefix\n", stderr);
        return;
    }
    for (size_t t = 0; t < first_DELTA_TABLES; ++t) {
        if (first_worker_replica[t].hidden || first_worker_replica[t].image) {
            fputs("LOWER_UNAVAILABLE live-mirror\n", stderr);
            return;
        }
    }

    uint64_t began = delta_ns();
    pid_t pid = fork();
    if (pid != 0) {
        fprintf(stderr, "LOWER_FORK %" PRId64 " %" PRIu64 " %" PRIu64 " %d\n",
                cut->function, began, delta_ns(), pid > 0);
        lower_worker = pid > 0 ? pid : 0;
        return;
    }
    lower_child = true;
    first_delta_child = true;
    first_owned = NULL;
    first_owned_side = -1;
    first_native_shared = NULL;
    first_prepare_ordered_tape = NULL;
    first_prepare_root_watching = false;
    first_expansion_trial_tape = NULL;
    first_track_expansion_clones = false;
    owned = NULL;
    owned_side = -1;
    track_expansion_clones = false;
    prepare_root_watching = false;
    GRef p = cut->program, c = cut->checker;
    if (owner_table(p, c, T_P_nodes).len <= CHECK) _exit(80);
    const int64_t errors = owner_table(p, c, T_P_diagnostics).len;
    const int64_t warnings = owner_table(p, c, T_P_warnings).len;
    uint64_t worker_start = delta_ns();
    if (lower_batch && !strcmp(lower_batch, "siblings")) {
        const int64_t siblings[] = {ALL_BINDINGS, ALL_BODIES, FINISH, CHECK};
        for (size_t i = 0; i < sizeof siblings / sizeof siblings[0]; ++i)
            g_fn145270(cut->base, p, c, siblings[i]);
    } else {
        g_fn145270(cut->base, p, c, LOWER);
    }
    fprintf(stderr, "LOWER_WORK %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64 "\n",
            worker_start, delta_ns(), owner_table(p, c, T_P_diagnostics).len - errors,
            owner_table(p, c, T_P_warnings).len - warnings);
    _exit(0);
}

static void lower_finish(LowerCheck *sample) {
    if (!sample->start) return;
    GRef p = sample->program, c = sample->checker;
    uint64_t end = delta_ns();
    const OwnerRows frames = owner_table(p, c, T_C_need_frames);
    if (frames.len == sample->frames) return;
    if (!lower_child && !lower_attempted && sample->function == lower_cut) lower_launch(sample);
    if (!lower_body(sample->function)) return;
    const OwnerRows specs = owner_table(p, c, T_C_specializations);
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    fprintf(stderr, "LOWER_BODY %c %" PRId64 " %" PRIu64 " %" PRIu64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 "\n",
            lower_child ? 'W' : 'P', sample->function, sample->start, end,
            frames.len - sample->frames, specs.len - sample->specs,
            owner_table(p, c, T_P_types).len - sample->types,
            owner_table(p, c, T_C_effects).len - sample->effects,
            nodes.len - sample->nodes,
            owner_table(p, c, T_P_symbols).len - sample->symbols,
            owner_table(p, c, T_P_warnings).len - sample->warnings,
            owner_table(p, c, T_P_diagnostics).len - sample->errors);
    if (!lower_trace) return;
    for (int64_t slot = sample->specs; slot < specs.len; ++slot) {
        const uint8_t *spec = owner_row(specs, slot, 56);
        const uint8_t *decl = owner_row(nodes, cell64(spec, 0), 64);
        fprintf(stderr, "LOWER_KEY %c %" PRId64 " %" PRId64 " %d %d %" PRId64 " %016" PRIx64 "\n",
                lower_child ? 'W' : 'P', sample->function, slot - sample->specs,
                cell32(decl, 16), cell32(decl, 20), cell64(spec, 24), (uint64_t)cell64(spec, 32));
    }
    for (int64_t slot = sample->frames; slot < frames.len; ++slot) {
        const uint8_t *frame = owner_row(frames, slot, 16);
        int64_t fn = cell64(frame, 0), parent = cell64(frame, 8);
        fprintf(stderr, "LOWER_FRAME %c %" PRId64 " %" PRId64 " %" PRId64 " %d %" PRId64 "\n",
                lower_child ? 'W' : 'P', sample->function, slot - sample->frames, fn,
                cell32(owner_row(nodes, fn, 64), 20), parent < sample->frames ? -1 : parent - sample->frames);
    }
}

static void lower_reap(void) {
    if (!lower_worker) return;
    int status;
    pid_t result;
    do { result = waitpid(lower_worker, &status, 0); } while (result < 0 && errno == EINTR);
    lower_worker = 0;
    fprintf(stderr, "LOWER_REAP %d\n", result < 0 ? -1 : status);
}
