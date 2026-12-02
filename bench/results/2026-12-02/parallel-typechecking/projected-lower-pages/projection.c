/* Copy just the guarded pages that only lower reads. The file is shared
 * as storage. Only the lower worker maps its pages over the guard holes. */
#include <sys/uio.h>

static SnapshotRange projection_ranges[1024];
static size_t projection_count;
static int projection_fd = -1;

static void projection_close(void) {
    if (projection_fd < 0) return;
    close(projection_fd);
    projection_fd = -1;
}

static bool projection_prepare(void) {
    struct iovec slices[sizeof projection_ranges / sizeof *projection_ranges];
    size_t bytes = 0;
    for (size_t i = 0; i < projection_count; ++i) {
        const SnapshotRange *range = &projection_ranges[i];
        const uintptr_t base = snapshot_tables[range->table].base + range->first * snapshot_page;
        const size_t count = (range->end - range->first) * snapshot_page;
        slices[i] = (struct iovec){(void *)base, count};
        bytes += count;
    }
    if (!bytes) return false;
    const uint64_t began = delta_ns();
    projection_fd = memfd_create("goose-lower-projection", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (projection_fd < 0) return false;
    ssize_t written;
    do { written = writev(projection_fd, slices, (int)projection_count); } while (written < 0 && errno == EINTR);
    if (written != (ssize_t)bytes ||
        fcntl(projection_fd, F_ADD_SEALS, F_SEAL_GROW | F_SEAL_SHRINK | F_SEAL_WRITE) != 0) {
        projection_close();
        return false;
    }
    fprintf(stderr, "LOWER_PROJECTION_PACK %zu %zu %" PRIu64 "\n", projection_count, bytes, delta_ns() - began);
    return true;
}

static bool projection_map(void) {
    if (projection_fd < 0) return true;
    const uint64_t began = delta_ns();
    const bool omit_first = getenv("GOOSE_LOWER_PROJECTION_REJECT") != NULL;
    size_t offset = 0;
    for (size_t i = 0; i < projection_count; ++i) {
        const SnapshotRange *range = &projection_ranges[i];
        void *base = (void *)(snapshot_tables[range->table].base + range->first * snapshot_page);
        const size_t bytes = (range->end - range->first) * snapshot_page;
        if (i == 0 && omit_first) (void)*(volatile const unsigned char *)base;
        void *mapped = mmap(base, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_FIXED, projection_fd, (off_t)offset);
        if (mapped != base) {
            fputs("LOWER_PROJECTION_REJECT map\n", stderr);
            projection_close();
            return false;
        }
        offset += bytes;
    }
    projection_close();
    fprintf(stderr, "LOWER_PROJECTION_MAP %zu %zu %" PRIu64 "\n", projection_count, offset, delta_ns() - began);
    return true;
}
