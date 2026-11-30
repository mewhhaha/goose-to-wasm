/* The worker reads originals only from its own read-only fork. */
#include <sys/uio.h>

static bool kernel_dirty_pages;
static pid_t original_process;
static int original_release = -1, pagemap_fd = -1;

static void hold_original_pages(void) {
    int pipe_fd[2];
    SPARSE_REQUIRE(pipe(pipe_fd) == 0);
    original_process = fork();
    SPARSE_REQUIRE(original_process >= 0);
    if (original_process == 0) {
        close(pipe_fd[1]);
        close(native_signals[1]);
        if (owned) close(owned_fd[1]);
        char byte;
        ssize_t n;
        do { n = read(pipe_fd[0], &byte, 1); } while (n < 0 && errno == EINTR);
        _exit(n == 0 ? 0 : 84);
    }
    SPARSE_REQUIRE(close(pipe_fd[0]) == 0);
    original_release = pipe_fd[1];
    pagemap_fd = open("/proc/self/pagemap", O_RDONLY | O_CLOEXEC);
    SPARSE_REQUIRE(pagemap_fd >= 0);
    int refs = open("/proc/self/clear_refs", O_WRONLY | O_CLOEXEC);
    SPARSE_REQUIRE(refs >= 0);
    SPARSE_REQUIRE(write(refs, "4", 1) == 1 && close(refs) == 0);
}

static size_t copy_original_batch(size_t base, const struct iovec *remote, size_t count) {
    if (!count) return 0;
    struct iovec local = {sparse_saved + base * native_page, count * native_page};
    ssize_t done;
    do { done = process_vm_readv(original_process, &local, 1, remote, count, 0); }
    while (done < 0 && errno == EINTR);
    SPARSE_REQUIRE(done >= 0 && (size_t)done == local.iov_len);
    return local.iov_len;
}

static void save_kernel_dirty_pages(void) {
    uint64_t begin = delta_ns();
    enum { PAGE_BATCH = 256, ENTRY_BATCH = 4096 };
    const uint64_t was_written = UINT64_C(1) << 55;
    const uint64_t has_data = (UINT64_C(1) << 63) | (UINT64_C(1) << 62);
    uint64_t entries[ENTRY_BATCH];
    struct iovec remote[PAGE_BATCH];
    size_t pending = 0, saved = 0, batches = 0, polled = 0;
    for (size_t i = 0; i < DELTA_TABLES; i++) {
        SparseBefore *table = &sparse_before[i];
        size_t pages = (table->limit - table->first) / native_page;
        for (size_t first = 0; first < pages;) {
            size_t n = pages - first;
            if (n > ENTRY_BATCH) n = ENTRY_BATCH;
            off_t offset = (off_t)(table->first / native_page + first) * (off_t)sizeof *entries;
            ssize_t read_bytes;
            do { read_bytes = pread(pagemap_fd, entries, n * sizeof *entries, offset); }
            while (read_bytes < 0 && errno == EINTR);
            SPARSE_REQUIRE(read_bytes == (ssize_t)(n * sizeof *entries));
            polled += n;
            for (size_t j = 0; j < n; j++) {
                if (!(entries[j] & was_written) || !(entries[j] & has_data)) continue;
                SPARSE_REQUIRE(saved < SPARSE_DIRTY);
                table->pages[first + j] = (uint32_t)saved + 1;
                remote[pending++] = (struct iovec){
                    (void *)(table->first + (first + j) * native_page), native_page};
                saved++;
                if (pending == PAGE_BATCH) {
                    copy_original_batch(saved - pending, remote, pending);
                    pending = 0;
                    batches++;
                }
            }
            first += n;
        }
    }
    if (pending) {
        copy_original_batch(saved - pending, remote, pending);
        batches++;
    }
    sparse_dirty = (sig_atomic_t)saved;
    SPARSE_REQUIRE(close(pagemap_fd) == 0 && close(original_release) == 0);
    int status;
    pid_t ended;
    do { ended = waitpid(original_process, &status, 0); } while (ended < 0 && errno == EINTR);
    SPARSE_REQUIRE(ended == original_process && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    native_shared->snapshot_ns = delta_ns() - begin;
    native_shared->snapshot_batches = batches;
    native_shared->snapshot_polled = polled;
}
