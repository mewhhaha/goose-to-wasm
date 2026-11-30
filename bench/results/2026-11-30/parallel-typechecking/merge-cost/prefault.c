static bool track_coordinator_pages, coordinator_prefault_started;
static pthread_t coordinator_prefault;
static uint64_t coordinator_prefault_time;
static size_t coordinator_prefault_pages, coordinator_prefault_errors;

// Only use whole pages belonging to tracked, independent runtime regions.
static size_t coordinator_pages(size_t table) {
    const SparseBefore *b = &sparse_before[table];
    const GArray *a = &b->array;
    if (!a->region || !b->watch || a->data != a->region->base ||
        a->data != a->region->entry || (uintptr_t)a->data % native_page)
        return 0;
    return (size_t)b->watch * (size_t)b->width / native_page;
}

static void coordinator_record_pages(void) {
    int fd = open("/proc/self/pagemap", O_RDONLY | O_CLOEXEC);
    SPARSE_REQUIRE(fd >= 0);
    uint64_t entries[256];
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        size_t count = coordinator_pages(table);
        if (!count) continue;
        off_t address = (off_t)((uintptr_t)sparse_before[table].array.data / native_page);
        size_t start = count;
        for (size_t at = 0; at < count;) {
            size_t batch = count - at;
            if (batch > sizeof entries / sizeof *entries) batch = sizeof entries / sizeof *entries;
            ssize_t n = pread(fd, entries, batch * sizeof *entries,
                              (address + (off_t)at) * (off_t)sizeof *entries);
            SPARSE_REQUIRE(n == (ssize_t)(batch * sizeof *entries));
            for (size_t i = 0; i < batch; ++i) {
                bool dirtied = (entries[i] & (UINT64_C(1) << 55)) != 0;
                if (dirtied && start == count) start = at + i;
                if (!dirtied && start < count) {
                    fprintf(stderr, "LIVE_ORDERED_WRITE %zu %zu %zu\n", table, start, at + i);
                    start = count;
                }
            }
            at += batch;
        }
        if (start < count)
            fprintf(stderr, "LIVE_ORDERED_WRITE %zu %zu %zu\n", table, start, count);
    }
    SPARSE_REQUIRE(close(fd) == 0);
}

static void *coordinator_populate_pages(void *argument) {
    const char *path = argument;
    const uint64_t start = delta_ns();
    FILE *f = fopen(path, "r");
    SPARSE_REQUIRE(f);
    size_t table, first, end;
    int n;
    while ((n = fscanf(f, "%zu %zu %zu", &table, &first, &end)) == 3) {
        SPARSE_REQUIRE(table < DELTA_TABLES && first < end &&
                       end <= coordinator_pages(table));
        void *base = sparse_before[table].array.data + first * native_page;
        size_t bytes = (end - first) * native_page;
        if (madvise(base, bytes, MADV_POPULATE_WRITE) == 0)
            coordinator_prefault_pages += end - first;
        else
            coordinator_prefault_errors++;
    }
    SPARSE_REQUIRE(n == EOF && fclose(f) == 0);
    coordinator_prefault_time = delta_ns() - start;
    return NULL;
}

static void coordinator_finish_pages(void) {
    if (track_coordinator_pages) {
        track_coordinator_pages = false;
        coordinator_record_pages();
    }
    if (coordinator_prefault_started) {
        uint64_t start = delta_ns();
        SPARSE_REQUIRE(pthread_join(coordinator_prefault, NULL) == 0);
        coordinator_prefault_started = false;
        fprintf(stderr, "LIVE_ORDERED_PREFAULT %zu %zu %" PRIu64 " %" PRIu64 "\n",
                coordinator_prefault_pages, coordinator_prefault_errors,
                coordinator_prefault_time, delta_ns() - start);
    }
}

static void coordinator_prepare_pages(void) {
    track_coordinator_pages = getenv("GOOSE_NATIVE_WRITE_INVENTORY") != NULL;
    const char *path = getenv("GOOSE_NATIVE_PREFAULT_PLAN");
    SPARSE_REQUIRE(!track_coordinator_pages || !path);
    if (track_coordinator_pages) {
        int fd = open("/proc/self/clear_refs", O_WRONLY | O_CLOEXEC);
        SPARSE_REQUIRE(fd >= 0 && write(fd, "4", 1) == 1 && close(fd) == 0);
    } else if (path) {
        coordinator_prefault_started = pthread_create(&coordinator_prefault, NULL,
                                                       coordinator_populate_pages, (void *)path) == 0;
        if (coordinator_prefault_started) SPARSE_REQUIRE(atexit(coordinator_finish_pages) == 0);
    }
}
