/* The worker writes new rows into shared pages beyond the inherited prefix.
   An incomplete first page remains private and is copied at publication. */
enum { APPEND_WINDOW = 64 << 20 };
static const size_t append_tables[] = {
    T_P_nodes, T_C_syntax_nodes, T_C_return_root_lists, T_C_effect_lists,
    T_C_environment_heads, T_C_specialization_rows, T_C_scopes,
};
static int append_fd = -1;
static size_t append_table_count;
static const uint8_t *append_parent_view;
static struct {
    size_t file_base, start, capacity;
} append_window[DELTA_TABLES];

static size_t append_file_size(void) {
    return append_table_count * (size_t)APPEND_WINDOW;
}

static void shared_appends_open(void) {
    const char *mode = getenv("GOOSE_NATIVE_SHARED_APPEND");
    if (!mode) return;
    if (!strcmp(mode, "nodes")) append_table_count = 2;
    else if (!strcmp(mode, "wide")) append_table_count = sizeof append_tables / sizeof *append_tables;
    else abort();
    append_fd = memfd_create("goose-worker-appends", MFD_CLOEXEC);
    SPARSE_REQUIRE(append_fd >= 0 && ftruncate(append_fd, (off_t)append_file_size()) == 0);
}

static void shared_appends_track(void) {
    for (size_t index = 0; index < append_table_count; index++) {
        size_t table = append_tables[index];
        const SparseBefore *before = &sparse_before[table];
        const GArray *a = &before->array;
        if (!a->len || !a->region || a->data != a->region->entry ||
            a->data != a->region->base || ((uintptr_t)a->data & (native_page - 1)))
            continue;
        SPARSE_REQUIRE(before->width > 0 && a->len == before->watch);
        size_t prefix = (size_t)a->len * (size_t)before->width;
        size_t partial = prefix & (native_page - 1);
        size_t overwrote = partial ? native_page : 0;
        SPARSE_REQUIRE(prefix <= SIZE_MAX - native_page);
        size_t first = (prefix + native_page - 1) & ~(native_page - 1);
        if (first >= a->region->usable) continue;
        size_t bytes = a->region->usable - first;
        if (bytes > APPEND_WINDOW - overwrote) bytes = APPEND_WINDOW - overwrote;
        bytes &= ~(native_page - 1);
        if (!bytes) continue;
        size_t file_base = index * (size_t)APPEND_WINDOW;
        void *address = a->data + first;
        void *claimed = mmap(address, bytes, PROT_READ | PROT_WRITE,
                             MAP_SHARED | MAP_FIXED, append_fd, (off_t)(file_base + overwrote));
        SPARSE_REQUIRE(claimed == address);
        append_window[table].file_base = file_base;
        append_window[table].start = partial;
        append_window[table].capacity = bytes + overwrote;
    }
}

static bool shared_append_publish(size_t table, const uint8_t *source,
                                  size_t bytes, SparseDiff *diff) {
    size_t start = append_window[table].start, capacity = append_window[table].capacity;
    if (!capacity || bytes > capacity - start) return false;
    size_t tail = start ? native_page - start : 0;
    if (tail > bytes) tail = bytes;
    size_t at = append_window[table].file_base + start;
    for (size_t done = 0; done < tail;) {
        ssize_t n = pwrite(append_fd, source + done, tail - done, (off_t)(at + done));
        if (n < 0 && errno == EINTR) continue;
        SPARSE_REQUIRE(n > 0);
        done += (size_t)n;
    }
    diff->shared_offset = at;
    diff->shared_bytes = bytes;
    native_shared->shared_append_bytes += bytes;
    native_shared->append_tail_bytes += tail;
    return true;
}

static void shared_appends_accept(void) {
    if (!native_shared->shared_append_bytes) return;
    SPARSE_REQUIRE(append_fd >= 0);
    append_parent_view = mmap(NULL, append_file_size(), PROT_READ, MAP_SHARED, append_fd, 0);
    SPARSE_REQUIRE(append_parent_view != MAP_FAILED);
}

static void shared_appends_close(void) {
    if (append_parent_view)
        SPARSE_REQUIRE(munmap((void *)append_parent_view, append_file_size()) == 0);
    if (append_fd >= 0) SPARSE_REQUIRE(close(append_fd) == 0);
    append_parent_view = NULL;
    append_fd = -1;
    append_table_count = 0;
}
