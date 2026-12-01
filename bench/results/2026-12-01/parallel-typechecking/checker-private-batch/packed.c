/* Stage selected pages in one contiguous file view, then install only the
   selected mappings on the checking thread. The writable file pages have a
   single owner by the time the worker starts checking. */
static bool late_packed_file(Checkout *task) {
    task->fd = memfd_create("goose-batch-image", MFD_CLOEXEC);
    if (task->fd < 0 || !task->copied || task->copied > INT64_MAX ||
        ftruncate(task->fd, (off_t)task->copied) != 0) return false;
    uint8_t *packed = mmap(NULL, task->copied, PROT_READ | PROT_WRITE,
                          MAP_SHARED, task->fd, 0);
    if (packed == MAP_FAILED) return false;
    for (size_t i = 0; i < task->copy_count; ++i) {
        const CheckoutCopy *part = &task->copies[i];
        memcpy(packed + part->offset, part->source, part->bytes);
    }
    return munmap(packed, task->copied) == 0;
}

static bool late_copy(Checkout *task) {
    const bool pack = getenv("GOOSE_ENGINE_THREAD_PACKED") != NULL;
    if (pack && task->trace) return false;
    task->copies = calloc(task->bytes/late_page, sizeof *task->copies);
    SPARSE_REQUIRE(task->copies);
    for (size_t i = 0; i < task->extent_count; ++i) {
        CheckoutExtent *extent = &task->extents[i];
        uint8_t *base = task->regions[extent->slot].base;
        size_t count = extent->bytes / late_page;
        if (extent->pages && mprotect(base, extent->bytes, PROT_NONE) != 0) return false;
        for (size_t page = 0; page < count;) {
            if (extent->pages && !extent->pages[page]) { ++page; continue; }
            size_t first = page++;
            while (page < count && (!extent->pages || extent->pages[page])) ++page;
            size_t offset = first * late_page, length = (page-first)*late_page;
            if (pack) {
                task->copies[task->copy_count++] = (CheckoutCopy){
                    .dest = base + offset, .source = extent->source + offset,
                    .bytes = length, .offset = task->copied,
                };
            } else {
                if (mprotect(base + offset, length, PROT_READ | PROT_WRITE) != 0)
                    return false;
                memcpy(base + offset, extent->source + offset, length);
            }
            task->copied += length;
        }
        if (task->trace && count) {
            SPARSE_REQUIRE(!extent->pages);
            extent->pages = calloc(count, 1);
            SPARSE_REQUIRE(extent->pages);
            if (mprotect(base, extent->bytes, PROT_NONE) != 0) return false;
        }
    }
    return !pack || late_packed_file(task);
}

static bool late_worker_map(Checkout *task) {
    if (task->fd < 0) return true;
    const uint64_t began = delta_ns();
    for (size_t i = 0; i < task->copy_count; ++i) {
        const CheckoutCopy *part = &task->copies[i];
        if (mmap(part->dest, part->bytes, PROT_READ | PROT_WRITE,
                 MAP_SHARED | MAP_FIXED, task->fd, (off_t)part->offset) != part->dest)
            return false;
    }
    fprintf(stderr, "LIVE_ENGINE_LANE_THREAD_MAP %zu %" PRIu64 "\n",
            task->copy_count, delta_ns()-began);
    return true;
}
