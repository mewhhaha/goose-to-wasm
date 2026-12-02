/* The install has finished writing the six arrays. Only packet and checker
   bookkeeping run until the helpers are joined, so their extents stay live. */
typedef struct {
    HugeExtent extents[3];
    size_t count, restored, rejected;
    pthread_t thread;
    bool started;
} PrepareSeamLane;

typedef struct {
    PrepareSeamLane lanes[3];
    size_t count;
    uint64_t start;
} PrepareSeamWork;

static void *collapse_prepare_seams(void *opaque) {
    PrepareSeamLane *lane = opaque;
    for (size_t i = 0; i < lane->count; ++i) {
        if (madvise((void *)lane->extents[i].first, huge_bytes, MADV_COLLAPSE) == 0)
            lane->restored++;
        else lane->rejected++;
    }
    return NULL;
}

static void begin_prepare_seams(PrepareSeamWork *work, GRef p, GRef c) {
    const char *request = getenv("GOOSE_NATIVE_PREPARE_SEAM_WORKERS");
    const char *mode = getenv("GOOSE_NATIVE_RESTORE_PREPARE_PAGES");
    if (!request || !mode || strcmp(mode, "seam") ||
        ((const DeltaProgram *)g_address(p))->P_jobs < 4) return;
    const int tables[] = {T_P_nodes, T_P_types, T_P_symbols, T_C_syntax_nodes,
                          T_C_effect_lists, T_C_return_root_lists};
    const size_t lanes = !strcmp(request, "3") ? 3 : 2;
    work->count = lanes;
    work->start = delta_ns();
    for (size_t i = 0; i < sizeof tables / sizeof *tables; ++i) {
        HugeExtent seam = prepare_restore_extent(p, c, tables[i], false);
        if (seam.first >= seam.end) continue;
        PrepareSeamLane *lane = &work->lanes[i % lanes];
        lane->extents[lane->count++] = seam;
    }
    for (size_t i = 0; i < lanes; ++i) {
        PrepareSeamLane *lane = &work->lanes[i];
        // The last lane either runs with the other lanes or on the coordinator
        // after cleanup. With one helper, this avoids a second thread launch.
        if (lane->count && (lanes == 3 || i == 0))
            lane->started = pthread_create(&lane->thread, NULL, collapse_prepare_seams, lane) == 0;
    }
}

static void finish_prepare_seams(PrepareSeamWork *work, GRef p, GRef c) {
    const uint64_t demand = delta_ns();
    size_t restored = 0, rejected = 0, helpers = 0;
    for (size_t i = 0; i < work->count; ++i) {
        PrepareSeamLane *lane = &work->lanes[i];
        if (!lane->started) collapse_prepare_seams(lane);
    }
    for (size_t i = 0; i < work->count; ++i) {
        PrepareSeamLane *lane = &work->lanes[i];
        if (lane->started) {
            SPARSE_REQUIRE(pthread_join(lane->thread, NULL) == 0);
            helpers++;
        }
        restored += lane->restored;
        rejected += lane->rejected;
    }
    const uint64_t end = delta_ns();
    fprintf(stderr, "LIVE_PREP_HUGE_RESTORE seam %zu %zu %" PRIu64 "\n",
            restored, rejected, end - work->start);
    fprintf(stderr, "LIVE_PREP_SEAM_OVERLAP %zu %" PRIu64 " %" PRIu64 "\n",
            helpers, demand - work->start, end - demand);
    report_data_pages("prepare-restored", p, c);
}
