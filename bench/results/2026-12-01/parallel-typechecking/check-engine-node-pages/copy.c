/* Move one private mapping into the original address range. Holes stay
   uncommitted during the copy, then receive the ordinary missing-page guard. */
static void engine_node_copy(void) {
    const uint64_t start = delta_ns();
    const size_t bytes = engine_node_page_size*engine_node_count;
    uint8_t *copy = mmap(NULL, bytes, PROT_READ | PROT_WRITE,
                         MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    SPARSE_REQUIRE(copy != MAP_FAILED);
    size_t kept = 0, ranges = 0;
    for (size_t i = 0; i < engine_node_count;) {
        if (!engine_node_flags[i]) { ++i; continue; }
        const size_t first = i++;
        while (i < engine_node_count && engine_node_flags[i]) ++i;
        const size_t offset = first*engine_node_page_size;
        memcpy(copy + offset, (const void *)(engine_node_first + offset),
               (i-first)*engine_node_page_size);
        kept += i-first;
        ++ranges;
    }
    void *target = (void *)engine_node_first;
    SPARSE_REQUIRE(mremap(copy, bytes, bytes, MREMAP_MAYMOVE | MREMAP_FIXED, target) == target);
    fprintf(stderr, "LIVE_ENGINE_LANE_NODE_MAP %d -2 %zu %zu %" PRIu64 "\n",
            engine_side, kept, ranges, delta_ns()-start);
}
