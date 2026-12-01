/* Launch the third body from the ordinary coordinator. Keep the launch
   image in the intermediary so delta comparison has unchanged bytes. */
enum { DIRECT_CUT_HISTORY = 4096 };
typedef struct {
    int64_t call, target, frames, depth;
    uint64_t time;
    bool eligible;
} DirectCut;

static DirectCut direct_cuts[DIRECT_CUT_HISTORY];
static size_t direct_cut_count;
static bool direct_initialized, direct_trace_cuts;
static int64_t direct_cut = -1;
static pid_t direct_keeper;
static uint64_t direct_launched;

static bool direct_body_available(GRef p) {
    const OwnerRows nodes = owner_rows(((DeltaProgram *)g_address(p))->P_nodes);
    if (BUILD_ORDERED_BODY >= nodes.len) return false;
    const g_t17 target = look_node((DeltaProgram *)g_address(p), BUILD_ORDERED_BODY);
    return target.f2 == 3 && (target.f1 & 384) == 0 && target.f8 >= 0;
}

static void direct_reap(void) {
    if (direct_keeper <= 0) return;
    const int status = await_build_process(direct_keeper);
    direct_keeper = 0;
    fprintf(stderr, "LIVE_BUILD_DIRECT_EXIT %d\n", status);
}

static void setup_direct_build(GRef p, GRef c) {
    if (direct_initialized) return;
    direct_initialized = true;
    direct_trace_cuts = getenv("GOOSE_NATIVE_DIRECT_CUTS") != NULL;
    const char *setting = getenv("GOOSE_NATIVE_DIRECT_BUILD");
    if (!setting) return;
    char *end;
    const int64_t call = strtoll(setting, &end, 10);
    SPARSE_REQUIRE(end != setting && !*end && call >= 0 && call != BUILD_ORDERED_CALL);
    SPARSE_REQUIRE(!getenv("GOOSE_LEASE_LOOKAHEAD"));
    direct_build_mode = 1;
    direct_cut = call;
    const int64_t nodes = owner_table(p, c, T_P_nodes).len;
    const int64_t types = owner_table(p, c, T_P_types).len;
    const int64_t symbols = owner_table(p, c, T_P_symbols).len;
    peer_create(-1, -1, nodes, types, symbols);
    if (getenv("GOOSE_NATIVE_INHERITED_RECEIPT")) make_inherited_slots();
}

static void trace_direct_cut(GRef p, GRef c, int64_t call, int64_t target) {
    const uint64_t now = delta_ns();
    if (call != BUILD_ORDERED_CALL) {
        DirectCut *entry = &direct_cuts[direct_cut_count++ % DIRECT_CUT_HISTORY];
        *entry = (DirectCut){call, target, owner_table(p, c, T_C_need_frames).len,
                            ((DeltaChecker *)g_address(c))->C_checking_count, now,
                            direct_body_available(p)};
        return;
    }
    const size_t count = direct_cut_count < DIRECT_CUT_HISTORY ? direct_cut_count : DIRECT_CUT_HISTORY;
    fprintf(stderr, "LIVE_BUILD_DIRECT_DEMAND %" PRIu64 " %zu\n", now, count);
    for (size_t i = direct_cut_count - count; i < direct_cut_count; ++i) {
        const DirectCut *x = &direct_cuts[i % DIRECT_CUT_HISTORY];
        fprintf(stderr, "LIVE_BUILD_DIRECT_CUT %" PRId64 " %" PRId64 " %" PRIu64
                        " %" PRId64 " %" PRId64 " %d\n",
                x->call, x->target, now - x->time, x->frames, x->depth, x->eligible);
    }
}

static void launch_direct_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {
    if (!direct_body_available(p) || gs_contain || g_transfer_pending || g_cpool_scratch_count) {
        fputs("LIVE_BUILD_DIRECT_UNAVAILABLE\n", stderr);
        return;
    }
    const uint64_t launch = delta_ns();
    owner_lengths(p, c, build_prefix_length);
    if (peer_exchange) {
        peer_exchange->node_limit = build_prefix_length[O_NODES];
        peer_exchange->type_limit = build_prefix_length[O_TYPES];
        peer_exchange->symbol_limit = build_prefix_length[O_SYMBOLS];
    }
    if (inherited_slot) prepare_inherited_receipt(p, c);
    create_build_packet();
    prepare_direct_build_journal(p, c);
    g_cpool_shutdown();
    const pid_t keeper = fork();
    if (keeper < 0) return;
    if (keeper > 0) {
        direct_keeper = keeper;
        direct_launched = launch;
        SPARSE_REQUIRE(atexit(direct_reap) == 0);
        begin_build_journal(p, c, false);
        fprintf(stderr, "LIVE_BUILD_DIRECT_LAUNCH %" PRId64 " %" PRIu64 " %" PRIu64
                        " %u\n", direct_cut, launch, delta_ns() - launch, inherited_at_cut);
        return;
    }
    const pid_t worker = stage_build_body(base, p, c, check);
    if (worker <= 0) _exit(1);
    _exit(await_build_process(worker) == 0 ? 0 : 1);
}
