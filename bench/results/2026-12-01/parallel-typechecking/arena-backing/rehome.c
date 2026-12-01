typedef struct {
    WorkerCopy tasks[ARENA_MAX_EXTENTS + copy_jobs];
    size_t count, next;
} ArenaRehome;

static void *rehome_arena_parts(void *argument) {
    ArenaRehome *work = argument;
    for (;;) {
        size_t index = __atomic_fetch_add(&work->next, 1, __ATOMIC_RELAXED);
        if (index >= work->count) return NULL;
        copy_worker_extent(&work->tasks[index]);
    }
}

static void rehome_arena_windows(GRef p, GRef c) {
    if (!arena_frozen || !arena_extent_count || !getenv("GOOSE_NATIVE_LIVE_ARENA_REHOME")) return;
    uint64_t start = delta_ns();
    ArenaRehome work = {0};
    for (size_t table = 0; table < HUGE_TABLE_COUNT; ++table) {
        HugeExtent live = huge_extent(p, c, huge_tables[table]);
        for (size_t i = 0; i < arena_extent_count; ++i) {
            const ArenaExtent *e = &arena_extents[i];
            uintptr_t first = ((uintptr_t)e->address + huge_bytes - 1) & ~(uintptr_t)(huge_bytes - 1);
            uintptr_t end = ((uintptr_t)e->address + e->bytes) & ~(uintptr_t)(huge_bytes - 1);
            if (first < live.first) first = live.first;
            if (end > live.end) end = live.end;
            if (first >= end) continue;
            const size_t windows = (end - first) / huge_bytes;
            const size_t per_task = windows >= 2 * copy_jobs ? (windows + copy_jobs - 1) / copy_jobs : windows;
            for (size_t at = 0; at < windows; at += per_task) {
                size_t last = at + per_task < windows ? at + per_task : windows;
                SPARSE_REQUIRE(work.count < sizeof work.tasks / sizeof *work.tasks);
                work.tasks[work.count++].extent =
                    (HugeExtent){first + at * huge_bytes, first + last * huge_bytes};
            }
        }
    }
    pthread_t workers[copy_jobs - 1];
    size_t started = 0;
    int64_t jobs = ((DeltaProgram *)g_address(p))->P_jobs;
    while (started < copy_jobs - 1 && (int64_t)started + 1 < jobs &&
           started + 1 < work.count &&
           pthread_create(&workers[started], NULL, rehome_arena_parts, &work) == 0)
        ++started;
    rehome_arena_parts(&work);
    for (size_t i = 0; i < started; ++i)
        SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
    size_t moved = 0, bytes = 0;
    for (size_t i = 0; i < work.count; ++i)
        if (work.tasks[i].copied) {
            ++moved;
            bytes += worker_copy_bytes(&work.tasks[i]);
        }
    fprintf(stderr, "LIVE_ARENA_REHOME %zu %zu %zu %" PRIu64 "\n",
            moved, work.count, bytes, delta_ns() - start);
}
