/* Only act after the child has replaced the inherited mapping. Until then
   populating the coordinator write side would eagerly copy shared pages. */
static void engine_node_prefault(void) {
    if ((++engine_node_poll & 31) || !__atomic_load_n(&engine_join->node_copy_ready, __ATOMIC_ACQUIRE)) return;
    const uint64_t start = delta_ns();
    uint8_t *writes = engine_node_parent_writes;
    engine_node_parent_writes = NULL;
    size_t pages = 0, ranges = 0;
    for (size_t i = 0; i < engine_node_count;) {
        if (!writes[i]) { ++i; continue; }
        const size_t first = i++;
        while (i < engine_node_count && writes[i]) ++i;
        void *address = (void *)(engine_node_first + first*engine_node_page_size);
        if (madvise(address, (i-first)*engine_node_page_size, MADV_POPULATE_WRITE) != 0) break;
        pages += i-first;
        ++ranges;
    }
    fprintf(stderr, "LIVE_ENGINE_LANE_NODE_MAP 0 -3 %zu %zu %" PRIu64 "\n", pages, ranges, delta_ns()-start);
    free(writes);
}
