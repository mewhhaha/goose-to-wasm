static void engine_checked_begin(GRef p, GRef c) {
    const char *mode = getenv("GOOSE_ENGINE_CHECKED_VIEW");
    if (!mode) return;
    SPARSE_REQUIRE(engine_node_mode == NODE_BASE);
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const size_t page = (size_t)sysconf(_SC_PAGESIZE);
    const uintptr_t begin = (uintptr_t)nodes.data;
    SPARSE_REQUIRE(page && !(page & (page-1)) && nodes.width == 64 && nodes.len > 0);
    SPARSE_REQUIRE(!(begin & (page-1)));
    const size_t bytes = ((size_t)nodes.len * nodes.width) & ~(page-1);
    g_checked_data = mmap(NULL, bytes, PROT_READ | PROT_WRITE,
                          MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    SPARSE_REQUIRE(g_checked_data != MAP_FAILED);
    g_checked_live = calloc(bytes/page, 1);
    SPARSE_REQUIRE(g_checked_live);
    g_checked_eager = !strcmp(mode, "eager");
    g_checked_shift = (unsigned)__builtin_ctzl(page);
    SPARSE_REQUIRE(mprotect((void *)begin, bytes, PROT_READ) == 0);
    g_checked_origin = begin;
    g_checked_bytes = bytes;
}

static void engine_checked_commit(void) {
    if (!g_checked_bytes) return;
    const uint64_t start = delta_ns();
    const size_t bytes = g_checked_bytes;
    const size_t page = (size_t)1 << g_checked_shift;
    const size_t count = bytes >> g_checked_shift;
    size_t spans = 0;
    SPARSE_REQUIRE(mprotect((void *)g_checked_origin, bytes, PROT_READ | PROT_WRITE) == 0);
    /* Stop translating before the checked pages move into the original
       addresses. No generated checker access runs during installation. */
    g_checked_bytes = 0;
    for (size_t i = 0; i < count;) {
        if (!g_checked_live[i]) { ++i; continue; }
        const size_t first = i++;
        while (i < count && g_checked_live[i]) ++i;
        void *dest = (void *)(g_checked_origin + first*page);
        const size_t span = (i-first)*page;
        void *result = mremap(g_checked_data + first*page, span, span,
                              MREMAP_FIXED | MREMAP_MAYMOVE, dest);
        SPARSE_REQUIRE(result == dest);
        ++spans;
    }
    SPARSE_REQUIRE(munmap(g_checked_data, bytes) == 0);
    free(g_checked_live);
    fprintf(stderr, "LIVE_ENGINE_LANE_CHECKED_VIEW %zu %zu %" PRIu64 "\n",
            g_checked_touched, spans, delta_ns()-start);
}
