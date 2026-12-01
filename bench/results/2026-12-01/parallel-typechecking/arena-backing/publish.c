static void arena_make_private(void) {
    if (arena_fd < 0 || arena_frozen) return;
    const uint64_t start = delta_ns();
    size_t bytes = 0;
    for (size_t i = 0; i < arena_extent_count; ++i) {
        const ArenaExtent *e = &arena_extents[i];
        void *mapping = mmap(e->address, e->bytes, PROT_READ | PROT_WRITE,
                             MAP_PRIVATE | MAP_FIXED, arena_fd, e->offset);
        SPARSE_REQUIRE(mapping == e->address);
        if (e->bytes >= ARENA_WINDOW) (void)madvise(mapping, e->bytes, MADV_HUGEPAGE);
        bytes += e->bytes;
    }
    SPARSE_REQUIRE(fcntl(arena_fd, F_ADD_SEALS, F_SEAL_WRITE | F_SEAL_GROW | F_SEAL_SHRINK) == 0);
    arena_frozen = true;
    fprintf(stderr, "LIVE_ARENA_PRIVATE %zu %zu %" PRIu64 "\n",
            arena_extent_count, bytes, delta_ns() - start);
}

static const ArenaExtent *arena_extent_for(const InheritedHole *h) {
    const uintptr_t address = (uintptr_t)h->address;
    for (size_t i = 0; i < arena_extent_count; ++i) {
        const ArenaExtent *extent = &arena_extents[i];
        uintptr_t base = (uintptr_t)extent->address;
        if (address >= base && address - base <= extent->bytes &&
            h->bytes <= extent->bytes - (address - base)) return extent;
    }
    return NULL;
}

static bool arena_borrow_launch(void) {
    if (!arena_frozen || arena_fd < 0) return false;
    const uint64_t start = delta_ns();
    for (size_t i = 0; i < inherited_hole_count; ++i)
        if (!arena_extent_for(&inherited_holes[i])) return false;
    const int fd = dup(arena_fd);
    if (fd < 0) return false;
    size_t count = 0, bytes = 0;
    for (; count < inherited_hole_count; ++count) {
        InheritedHole *h = &inherited_holes[count];
        const ArenaExtent *e = arena_extent_for(h);
        off_t offset = e->offset + (off_t)((uintptr_t)h->address - (uintptr_t)e->address);
        void *image = mmap(NULL, h->bytes, PROT_READ, MAP_SHARED, fd, offset);
        if (image == MAP_FAILED) break;
        h->image = image;
        bytes += h->bytes;
    }
    if (count != inherited_hole_count) {
        for (size_t i = 0; i < count; ++i) {
            InheritedHole *h = &inherited_holes[i];
            SPARSE_REQUIRE(munmap(h->image, h->bytes) == 0);
            h->image = NULL;
        }
        close(fd);
        return false;
    }
    for (size_t i = 0; i < count; ++i) {
        InheritedHole *h = &inherited_holes[i];
        /* The complete launch bytes are present, including pages that a
           sparse image would leave absent. The writable view is inherited. */
        const ArenaExtent *e = arena_extent_for(h);
        for (size_t table = 0; table < DELTA_TABLES; ++table) {
            SparseReplica *r = &worker_replica[table];
            if (!r->keep || sparse_before[table].array.region != e->region) continue;
            const size_t first = ((uintptr_t)h->address - r->original) / native_page;
            SPARSE_REQUIRE(first <= r->pages && h->bytes / native_page <= r->pages - first);
            memset(r->keep + first, 1, h->bytes / native_page);
            break;
        }
        h->populated = h->installed = true;
    }
    launch_mirror_fd = fd;
    fprintf(stderr, "LIVE_ARENA_BORROW %zu %zu %" PRIu64 "\n",
            count, bytes, delta_ns() - start);
    return true;
}
