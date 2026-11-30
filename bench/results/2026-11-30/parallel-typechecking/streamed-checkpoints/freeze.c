/* A checkpoint's file-backed bytes become immutable before the worker resumes.
 * Dirty private pages are published in an override range for the next reader. */
typedef struct {
    uintptr_t first, limit;
    size_t file;
    volatile sig_atomic_t *dirty;
} FrozenAppend;

static FrozenAppend frozen_appends[DELTA_TABLES];
static bool freeze_appends;
static size_t sparse_copy(const void *data, size_t size);

static void write_append_page(const uint8_t *bytes, size_t size, size_t file) {
    for (size_t done = 0; done < size;) {
        ssize_t n = pwrite(append_fd, bytes + done, size - done, (off_t)(file + done));
        if (n < 0 && errno == EINTR) continue;
        SPARSE_REQUIRE(n > 0);
        done += (size_t)n;
    }
}

static void freeze_worker_appends(void) {
    size_t mask = native_page - 1;
    for (size_t i = 0; i < append_table_count; ++i) {
        size_t table = append_tables[i];
        const SparseDiff *diff = &native_shared->tables[table];
        if (!diff->shared_bytes) continue;
        size_t file_start = (diff->shared_offset + mask) & ~mask;
        size_t file_end = (diff->shared_offset + diff->shared_bytes + mask) & ~mask;
        if (file_end <= file_start) continue;
        const SparseBefore *b = &sparse_before[table];
        uint8_t *first = b->array.data + (((size_t)b->array.len * (size_t)b->width + mask) & ~mask);
        size_t bytes = file_end - file_start;
        size_t count = bytes / native_page;
        FrozenAppend *view = &frozen_appends[table];
        view->dirty = calloc(count, sizeof *view->dirty);
        SPARSE_REQUIRE(view->dirty);
        SPARSE_REQUIRE(mmap(first, bytes, PROT_READ, MAP_PRIVATE | MAP_FIXED, append_fd,
                           (off_t)file_start) == first);
        view->first = (uintptr_t)first;
        view->limit = view->first + bytes;
        view->file = file_start;
        native_shared->frozen_pages += count;
    }
}

static bool frozen_append_fault(uintptr_t page) {
    for (size_t i = 0; i < append_table_count; ++i) {
        const FrozenAppend *range = &frozen_appends[append_tables[i]];
        if (page < range->first || page >= range->limit) continue;
        size_t slot = (page - range->first) / native_page;
        if (range->dirty[slot]) _exit(87);
        range->dirty[slot] = 1;
        if (mprotect((void *)page, native_page, PROT_READ | PROT_WRITE) != 0) _exit(88);
        return true;
    }
    return false;
}

static void record_append_patch(SparseDiff *diff, size_t off) {
    uint32_t id = (uint32_t)(off / native_page);
    SPARSE_REQUIRE((size_t)id * native_page == off && off < append_file_size());
    sparse_copy(&id, sizeof id);
    diff->patch_pages++;
}

static void publish_append_patches(size_t table, SparseDiff *diff) {
    const FrozenAppend *view = &frozen_appends[table];
    for (size_t n = 0; n < (view->limit - view->first) / native_page; ++n) {
        if (!view->dirty[n]) continue;
        size_t off = view->file + n * native_page;
        write_append_page((const uint8_t *)view->first + n * native_page, native_page,
                          append_file_size() + off);
        record_append_patch(diff, off);
    }
    native_shared->append_patch_pages += diff->patch_pages;
}

static void remap_append_patches(void) {
    for (size_t t = 0; t < append_table_count; ++t) {
        const SparseDiff *diff = &native_shared->tables[append_tables[t]];
        size_t n = diff->patch_pages;
        SPARSE_REQUIRE(diff->patch_at <= native_shared->bytes &&
                       n <= (native_shared->bytes - diff->patch_at) / 4);
        const uint8_t *ids = native_shared->data + diff->patch_at;
        for (size_t i = 0; i < n;) {
            uint32_t first = (uint32_t)cell32(ids, i * 4);
            size_t file = (size_t)first * native_page;
            size_t end = i + 1;
            while (end < n && (uint32_t)cell32(ids, end * 4) == first + end - i)
                end++;
            size_t bytes = (end - i) * native_page;
            SPARSE_REQUIRE(file <= append_file_size() && bytes <= append_file_size() - file);
            void *at = (void *)(append_parent_view + file);
            SPARSE_REQUIRE(mmap(at, bytes, PROT_READ, MAP_PRIVATE | MAP_FIXED, append_fd,
                               (off_t)(append_file_size() + file)) == at);
            i = end;
        }
    }
}
