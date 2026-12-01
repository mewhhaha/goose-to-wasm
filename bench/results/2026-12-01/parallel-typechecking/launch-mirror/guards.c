static void discard_guard_views(void) {
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        InheritedHole *h = &inherited_holes[i];
        if (!h->guard_view) continue;
        SPARSE_REQUIRE(munmap(h->guard_view, h->bytes) == 0);
        h->guard_view = NULL;
    }
}

static bool prepare_guard_views(void) {
    if (!getenv("GOOSE_NATIVE_LAUNCH_MIRROR_GUARDS")) return false;
    size_t guards = 0;
    uint64_t start = delta_ns();
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        InheritedHole *h = &inherited_holes[i];
        void *view = h->populated ?
            mmap(NULL, h->bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE,
                 launch_mirror_fd, (off_t)h->mirror_offset) :
            mmap(NULL, h->bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (view == MAP_FAILED) goto fallback;
        h->guard_view = view;
        size_t pages = h->bytes / native_page;
        for (size_t first = 0; first < pages;) {
            if (h->keep[first]) { ++first; continue; }
            size_t end = first + 1;
            while (end < pages && !h->keep[end]) ++end;
            if (!guard_replica_range(h->guard_view + first * native_page,
                                     (end - first) * native_page))
                goto fallback;
            ++guards;
            first = end;
        }
    }
    fprintf(stderr, "LIVE_LAUNCH_MIRROR_GUARDS %zu %" PRIu64 "\n", guards, delta_ns() - start);
    return true;
fallback:
    discard_guard_views();
    return false;
}
