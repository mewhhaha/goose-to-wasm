typedef struct {
    uintptr_t first_page;
    size_t pages;
} EngineInventory;

static EngineInventory engine_inventory[DELTA_TABLES];
static int engine_inventory_fd = -1;

static void engine_inventory_open(GRef p, GRef c) {
    if (!getenv("GOOSE_ENGINE_PAGE_INVENTORY")) return;
    SPARSE_REQUIRE(engine_no_fork || engine_idle_fork);
    engine_inventory_fd = open("/proc/self/pagemap", O_RDONLY | O_CLOEXEC);
    SPARSE_REQUIRE(engine_inventory_fd >= 0);
    const size_t page = (size_t)sysconf(_SC_PAGESIZE);
    SPARSE_REQUIRE(page && !(page & (page - 1)));
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        const OwnerRows rows = owner_table(p, c, (int)i);
        if (!rows.len || !rows.width) continue;
        const uintptr_t data = (uintptr_t)rows.data;
        const size_t bytes = (size_t)rows.len * rows.width;
        const uintptr_t first = (data + page - 1) / page;
        const uintptr_t end = (data + bytes) / page;
        if (first < end && end - first >= 16) engine_inventory[i] = (EngineInventory){first, end-first};
    }
}

static void engine_inventory_mark(const char *event) {
    if (engine_inventory_fd < 0) return;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        const EngineInventory range = engine_inventory[table];
        if (!range.pages) continue;
        uint64_t flags[1024];
        size_t present = 0, exclusive = 0;
        for (size_t done = 0; done < range.pages;) {
            size_t count = range.pages - done;
            if (count > sizeof flags / sizeof *flags) count = sizeof flags / sizeof *flags;
            size_t bytes = count * sizeof *flags;
            ssize_t n;
            do { n = pread(engine_inventory_fd, flags, bytes,
                          (off_t)(range.first_page + done) * (off_t)sizeof *flags); }
            while (n < 0 && errno == EINTR);
            SPARSE_REQUIRE(n == (ssize_t)bytes);
            for (size_t i = 0; i < count; ++i) {
                if (!(flags[i] & (UINT64_C(1) << 63))) continue;
                ++present;
                if (flags[i] & (UINT64_C(1) << 56)) ++exclusive;
            }
            done += count;
        }
        fprintf(stderr, "LIVE_ENGINE_LANE_PAGES %s %zu %zu %zu %zu\n",
                event, table, range.pages, present, exclusive);
    }
}
