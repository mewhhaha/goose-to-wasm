static void node_overlay_start(const SparseBefore *before) {
    const char *mode = getenv("GOOSE_NATIVE_NODE_OVERLAY");
    if (!mode) return;
    node_overlay_audit = !strcmp(mode, "audit");
    SPARSE_REQUIRE(node_overlay_audit || !strcmp(mode, "on"));
    SPARSE_REQUIRE(native_page == OVERLAY_PAGE && before->width == 64 && !peer_exchange);
    uintptr_t base = (uintptr_t)before->array.data;
    SPARSE_REQUIRE(!(base & (OVERLAY_PAGE - 1)));
    size_t bytes = ((size_t)before->watch * 64) & ~(size_t)(OVERLAY_PAGE - 1);
    SPARSE_REQUIRE(bytes);
    node_overlay_marked = calloc(bytes / OVERLAY_PAGE, 1);
    node_overlay_data = mmap(NULL, bytes, PROT_READ | PROT_WRITE,
                             MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(node_overlay_marked && node_overlay_data != MAP_FAILED);
    if (node_overlay_audit) SPARSE_REQUIRE(mprotect((void *)base, bytes, PROT_READ) == 0);
    node_overlay_count = 0;
    node_overlay_base = base;
    node_overlay_bytes = bytes;
}

static void node_overlay_flush(void) {
    if (!node_overlay_bytes) return;
    uint64_t began = delta_ns();
    unsigned char *base = (unsigned char *)node_overlay_base;
    size_t bytes = node_overlay_bytes;
    node_overlay_bytes = 0;
    if (node_overlay_audit)
        SPARSE_REQUIRE(mprotect(base, bytes, PROT_READ | PROT_WRITE) == 0);
    for (size_t i = 0; i < bytes / OVERLAY_PAGE; i++) {
        if (!node_overlay_marked[i]) continue;
        size_t first = i * OVERLAY_PAGE;
        memcpy(base + first, node_overlay_data + first, OVERLAY_PAGE);
    }
    SPARSE_REQUIRE(munmap(node_overlay_data, bytes) == 0);
    free(node_overlay_marked);
    fprintf(stderr, "NATIVE_NODE_OVERLAY %zu %" PRIu64 "\n",
            node_overlay_count, delta_ns() - began);
}

static int node_overlay_wait(pid_t worker) {
    int status;
    pid_t got;
    do { got = waitpid(worker, &status, 0); } while (got < 0 && errno == EINTR);
    SPARSE_REQUIRE(got == worker);
    return status;
}
