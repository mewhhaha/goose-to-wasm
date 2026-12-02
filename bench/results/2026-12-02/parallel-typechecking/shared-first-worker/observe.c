/* The observer starts from the same first-worker snapshot. Its private
 * results are diagnostic, and never enter a compiler result packet. */
static bool first_member_child;
static bool first_member_configured;
static bool first_member_keys;
static int first_member_mode;
static uint8_t *first_member_pages[first_DELTA_TABLES];

static int first_member_option(void) {
    if (!first_member_configured) {
        const char *request = combined_first_getenv("GOOSE_MEMBER_PROBE");
        if (request && !strcmp(request, "direct")) first_member_mode = 1;
        if (request && !strcmp(request, "annotation")) first_member_mode = 2;
        if (request && !strcmp(request, "headers")) first_member_mode = 3;
        if (request && !strcmp(request, "leaves")) first_member_mode = 4;
        first_member_keys = combined_first_getenv("GOOSE_MEMBER_KEYS") != NULL;
        first_member_configured = true;
    }
    return first_member_mode;
}

static FirstMemberStamp first_member_enter(GRef p, GRef c, int64_t fn) {
    switch (fn) {
    case 226773: /* validateMemberRequirements */
    case 265678: /* annotation */
    case 229338: /* effectHeaders */
    case 244625: /* lambdaExpression */
    case 286275: /* providerBlock */
    case 294074: /* inferScheduledGlobal */
        break;
    default:
        return (FirstMemberStamp){0};
    }
    if (!first_member_option() || (first_delta_child && !first_member_child) || delta_child)
        return (FirstMemberStamp){0};
    return (FirstMemberStamp){
        .start = first_delta_ns(), .fn = fn,
        .frames = first_owner_table(p, c, T_C_need_frames).len,
        .specs = first_owner_table(p, c, T_C_specializations).len,
        .diagnostics = first_owner_table(p, c, T_P_diagnostics).len,
        .program = p, .checker = c,
    };
}

static void first_member_exit(FirstMemberStamp *stamp) {
    if (!stamp->start) return;
    uint64_t end = first_delta_ns();
    GRef p = stamp->program, c = stamp->checker;
    int64_t frames = first_owner_table(p, c, T_C_need_frames).len - stamp->frames;
    if (!frames) return;
    int64_t specs = first_owner_table(p, c, T_C_specializations).len - stamp->specs;
    int64_t diagnostics = first_owner_table(p, c, T_P_diagnostics).len - stamp->diagnostics;
    fprintf(stderr, "LIVE_MEMBER_BODY %c %" PRId64 " %" PRIu64 " %" PRIu64
            " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            first_member_child ? 'W' : 'P', stamp->fn, stamp->start, end,
            frames, specs, diagnostics);
    if (!first_member_keys || !specs) return;
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    first_OwnerRows rows = first_owner_table(p, c, T_C_specializations);
    for (int64_t slot = stamp->specs; slot < rows.len; ++slot) {
        const uint8_t *spec = first_owner_row(rows, slot, 56);
        const uint8_t *decl = first_owner_row(nodes, first_cell64(spec, 0), 64);
        fprintf(stderr, "LIVE_MEMBER_KEY %c %" PRId64 " %" PRIu64 " %" PRId64
                " %d %d %" PRId64 " %016" PRIx64 "\n",
                first_member_child ? 'W' : 'P', stamp->fn, stamp->start,
                slot - stamp->specs, first_cell32(decl, 16), first_cell32(decl, 20),
                first_cell64(spec, 24), (uint64_t)first_cell64(spec, 32));
    }
}

static void first_member_fault(int signal, siginfo_t *info, void *ucontext) {
    (void)signal; (void)ucontext;
    const uintptr_t address = (uintptr_t)info->si_addr;
    for (size_t table = 0; table < first_DELTA_TABLES; ++table) {
        const first_SparseReplica *r = &first_worker_replica[table];
        if (address < r->original) continue;
        size_t page = (address - r->original) / first_native_page;
        if (page >= r->pages) continue;
        if (first_member_pages[table] && !first_member_pages[table][page]) {
            first_member_pages[table][page] = 1;
            void *start = (void *)(r->original + page * first_native_page);
            if (mprotect(start, first_native_page, PROT_READ | PROT_WRITE) != 0) _exit(80);
            return;
        }
        if (r->hidden && !r->keep[page]) {
            first_report_sparse_hole(table, page);
            _exit(96);
        }
    }
    _exit(81);
}

static void first_member_start_census(const char *plan) {
    /* Use the same tables and page boundaries as the sparse mirror. Neither
     * the protections nor the accounting cross this private fork boundary. */
    SPARSE_REQUIRE(!first_dual_snapshot);
    first_hybrid_sparse = true;
    SPARSE_REQUIRE(first_read_replica_plan(plan));
    for (size_t table = 0; table < first_DELTA_TABLES; ++table) {
        const first_SparseReplica *r = &first_worker_replica[table];
        if (!r->pages) continue;
        first_member_pages[table] = calloc(r->pages, 1);
        SPARSE_REQUIRE(first_member_pages[table]);
        SPARSE_REQUIRE(mprotect((void *)r->original, r->pages * first_native_page,
                               PROT_NONE) == 0);
    }
}

static void first_member_report_census(void) {
    for (size_t table = 0; table < first_DELTA_TABLES; ++table) {
        const uint8_t *pages = first_member_pages[table];
        if (!pages) continue;
        size_t count = first_worker_replica[table].pages;
        for (size_t first = 0; first < count;) {
            size_t end = first + 1;
            while (end < count && pages[end] == pages[first]) ++end;
            if (pages[first]) fprintf(stderr, "LIVE_MEMBER_ACCESS %zu %zu %zu\n", table, first, end);
            first = end;
        }
    }
}

static pid_t first_member_start(int64_t base, GRef p, GRef c, LeaseCheck check) {
    int mode = first_member_option();
    if (!mode) return 0;
    if (first_dual_snapshot && !first_replica_early_guard) {
        fputs("LIVE_MEMBER_UNAVAILABLE sparse-guard\n", stderr);
        return 0;
    }
    uint64_t start = first_delta_ns();
    pid_t pid = fork();
    if (pid != 0) {
        fprintf(stderr, "LIVE_MEMBER_FORK %d %" PRIu64 " %" PRIu64 "\n",
                pid > 0, start, first_delta_ns());
        return pid > 0 ? pid : 0;
    }

    /* Use the inherited private arrays, before the compile worker binds
     * its shared append mappings or writes its ownership tape. */
    first_member_child = true;
    first_owned_side = -1;
    first_owned = NULL;
    first_track_expansion_clones = false;
    first_native_shared = NULL;
    first_owner_stop();
    for (int i = 0; i < 2; ++i) {
        close(first_native_signals[i]);
        close(first_owned_fd[i]);
    }
    struct sigaction fault = {.sa_flags = SA_SIGINFO, .sa_sigaction = first_member_fault};
    if (sigaction(SIGSEGV, &fault, NULL) != 0) _exit(80);
    int64_t diagnostics = first_owner_table(p, c, T_P_diagnostics).len;
    int64_t warnings = first_owner_table(p, c, T_P_warnings).len;
    int64_t nodes = first_owner_table(p, c, T_P_nodes).len;
    if (nodes <= 294074) _exit(82);
    const char *census = combined_first_getenv("GOOSE_MEMBER_CENSUS");
    if (census) first_member_start_census(census);
    if (mode == 4) {
        check(base, p, c, 294074);
        check(base, p, c, 244625);
        check(base, p, c, 286275);
    } else {
        int64_t prelude = mode == 2 ? 265678 : mode == 3 ? 229338 : -1;
        if (prelude >= 0) check(base, p, c, prelude);
        check(base, p, c, 226773);
    }

    int64_t added = first_owner_table(p, c, T_P_diagnostics).len - diagnostics;
    int64_t warned = first_owner_table(p, c, T_P_warnings).len - warnings;
    fprintf(stderr, "LIVE_MEMBER_RESULT %d %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64 "\n",
            mode, start, first_delta_ns(), added, warned);
    if (census) first_member_report_census();
    _exit(0);
}

static void first_member_reap(pid_t pid) {
    if (pid <= 0) return;
    uint64_t began = first_delta_ns();
    int status;
    pid_t got;
    do { got = waitpid(pid, &status, 0); } while (got < 0 && errno == EINTR);
    SPARSE_REQUIRE(got == pid);
    fprintf(stderr, "LIVE_MEMBER_EXIT %d %d %" PRIu64 "\n",
            WIFEXITED(status) ? WEXITSTATUS(status) : -1,
            WIFSIGNALED(status) ? WTERMSIG(status) : 0,
            first_delta_ns() - began);
}
