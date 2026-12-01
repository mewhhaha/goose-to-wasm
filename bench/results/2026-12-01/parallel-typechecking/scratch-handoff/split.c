/* Soft-dirty is often charged to a whole huge mapping. Split only the
   child's inherited table mappings so the delta can see smaller writes.
   The parent's mappings and the file-backed append tails stay in place. */
static void split_delta_worker_pages(void) {
    if (!getenv("GOOSE_NATIVE_ALLOC_SPLIT_WORKER_PAGES")) return;
    const size_t huge = 2 * 1024 * 1024;
    if (!delta_page || huge % delta_page || delta_page >= huge) return;
    const uint64_t start = delta_ns();
    size_t tables = 0, pages = 0, failures = 0;
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        const DeltaBefore *old = &delta_before[i];
        if (old->array.len <= 0 || old->table.width <= 0 ||
            (uint64_t)old->array.len > SIZE_MAX / (uint64_t)old->table.width)
            continue;
        const size_t bytes = (size_t)old->array.len * (size_t)old->table.width;
        if (bytes < huge) continue;
        const uintptr_t base = (uintptr_t)old->array.data;
        if (base > UINTPTR_MAX - bytes || base > UINTPTR_MAX - delta_page + 1) continue;
        const uintptr_t first = ((base + delta_page - 1) / delta_page) * delta_page;
        const uintptr_t end = ((base + bytes) / delta_page) * delta_page;
        if (first >= end) continue;
        tables++;
        if (madvise((void *)first, end - first, MADV_NOHUGEPAGE) != 0) failures++;
        uintptr_t page = first;
        while (page < end) {
            if (mprotect((void *)page, delta_page, PROT_READ) == 0) {
                if (mprotect((void *)page, delta_page, PROT_READ | PROT_WRITE) != 0) _exit(8);
                pages++;
            } else failures++;
            const size_t advance = huge - page % huge;
            if (advance >= end - page) break;
            page += advance;
        }
    }
    fprintf(stderr, "LIVE_BUILD_SPLIT_MAPPINGS %zu %zu %zu %" PRIu64 "\n",
            tables, pages, failures, delta_ns() - start);
}
