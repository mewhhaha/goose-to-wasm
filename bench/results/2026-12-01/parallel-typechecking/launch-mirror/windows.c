/* Each copied launch window has a read-only reference image. The
   worker's canonical view is a private mapping of those same bytes. */
static size_t launch_mirror_extent(void) {
    size_t bytes = 0;
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        InheritedHole *h = &inherited_holes[i];
        if (!h->populated) continue;
        SPARSE_REQUIRE(h->bytes <= INT64_MAX - bytes);
        h->mirror_offset = bytes;
        bytes += h->bytes;
    }
    return bytes;
}

static bool open_launch_mirror(void) {
    size_t bytes = launch_mirror_extent();
    if (!bytes) return false;
    launch_mirror_fd = memfd_create("goose-launch-mirror", MFD_CLOEXEC);
    if (launch_mirror_fd < 0) return false;
    if (ftruncate(launch_mirror_fd, (off_t)bytes) != 0) return false;
    return true;
}

static void bind_launch_mirror(SparseBefore *table) {
    if (launch_mirror_fd < 0 || worker_access_probe) return;
    const size_t page_count = (table->limit - table->first) / native_page;
    const size_t granule = native_page * native_granule;
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        const InheritedHole *h = &inherited_holes[i];
        if (!h->image) continue;
        const uintptr_t base = (uintptr_t)h->address, end = base + h->bytes;
        uintptr_t first = base > table->first ? base : table->first;
        uintptr_t limit = end < table->limit ? end : table->limit;
        if (first >= limit) continue;
        first = table->first + ((first - table->first + granule - 1) & ~(granule - 1));
        if (limit != table->limit)
            limit = table->first + ((limit - table->first) & ~(granule - 1));
        if (first >= limit) continue;
        if (!table->mirror) {
            table->mirror = calloc(page_count, sizeof *table->mirror);
            SPARSE_REQUIRE(table->mirror);
        }
        SPARSE_REQUIRE(mprotect((void *)first, limit - first, PROT_READ | PROT_WRITE) == 0);
        for (uintptr_t page = first; page < limit; page += native_page) {
            size_t offset = page - base;
            if (h->keep[offset / native_page]) {
                table->mirror[(page - table->first) / native_page] = h->image + offset;
                ++launch_mirror_pages;
            }
        }
    }
}

static void end_launch_mirror_tracking(void) {
    if (launch_mirror_fd < 0) return;
    SPARSE_REQUIRE(close(launch_mirror_fd) == 0);
    launch_mirror_fd = -1;
    fprintf(stderr, "LIVE_LAUNCH_MIRROR_TRACK %zu\n", launch_mirror_pages);
}
