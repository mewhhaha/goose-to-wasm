static void snapshot_fresh_scratch(void) {
    const uint64_t began = delta_ns();
    size_t bytes = 0;
    for (int64_t slot = -1; slot < g_region_peak &&
         snapshot_scratch_count < sizeof snapshot_scratch / sizeof *snapshot_scratch; ++slot) {
        const GRegion *region = slot < 0 ? &g_fixed_region : &g_regions[slot];
        const uintptr_t base = (uintptr_t)region->base, top = (uintptr_t)region->stack.top;
        if (!base || base % snapshot_page || top < base || region->high_water > region->usable ||
            region->high_water <= top - base || (uintptr_t)region->entry > top) continue;
        // A live allocation ends at or below top. Keep its final partial page.
        const size_t first = (top - base + snapshot_page - 1) & ~(snapshot_page - 1);
        const size_t end = region->high_water & ~(snapshot_page - 1);
        if (end <= first || end - first < 4 * snapshot_page) continue;
        void *start = (void *)(base + first);
        const size_t length = end - first;
        if (madvise(start, length, MADV_WIPEONFORK) != 0) continue;
        snapshot_scratch[snapshot_scratch_count++] = (SnapshotScratch){start, length};
        bytes += length;
    }
    fprintf(stderr, "LOWER_COW_SCRATCH %zu %zu %" PRIu64 "\n", snapshot_scratch_count, bytes, delta_ns() - began);
}
