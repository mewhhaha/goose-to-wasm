/* Reserve and commit storage before the ordered checker state is ready.
   The priming thread sees a page plan and sizes only. The coordinator
   copies the live image at the ordinary checkpoint. */
typedef struct {
    uint8_t *base, *keep;
    size_t bytes;
} PrimedExtent;

typedef struct {
    PrimedExtent *extents;
    size_t count, page, usable, reserved, mapped;
    const char *path;
    pthread_t thread;
    bool started, valid;
} PrimedImage;

static PrimedImage late_prime_image;

static void late_prime_dispose(void) {
    PrimedImage *prime = &late_prime_image;
    if (!prime->extents) return;
    for (size_t i = 0; i < prime->count; ++i) {
        PrimedExtent *extent = &prime->extents[i];
        if (extent->base) SPARSE_REQUIRE(munmap(extent->base, prime->reserved) == 0);
        free(extent->keep);
    }
    free(prime->extents);
    prime->extents = NULL;
}

static bool late_prime_read(PrimedImage *prime) {
    FILE *file = fopen(prime->path, "r");
    if (!file) return false;
    PrimedExtent *extent = NULL;
    size_t first, end;
    char tag;
    int scanned;
    bool valid = true;
    while ((scanned = fscanf(file, " %c %zu %zu", &tag, &first, &end)) == 3) {
        if (tag == 'T') {
            if (first >= prime->count || !end || end > prime->usable / prime->page ||
                prime->extents[first].keep) {
                valid = false;
                break;
            }
            extent = &prime->extents[first];
            extent->bytes = end * prime->page;
            extent->keep = calloc(end, 1);
            if (!extent->keep) { valid = false; break; }
        } else if (tag == 'R' && extent && first < end && end <= extent->bytes / prime->page) {
            memset(extent->keep + first, 1, end-first);
        } else {
            valid = false;
            break;
        }
    }
    valid &= scanned == EOF && !ferror(file);
    SPARSE_REQUIRE(fclose(file) == 0);
    return valid;
}

static bool late_prime_reserve(PrimedImage *prime) {
    for (size_t i = 0; i < prime->count; ++i) {
        PrimedExtent *extent = &prime->extents[i];
        if (!extent->keep) continue;
        extent->base = gs_os_reserve(prime->usable, prime->reserved);
        if (!extent->base || mprotect(extent->base, extent->bytes, PROT_NONE) != 0)
            return false;
        size_t count = extent->bytes / prime->page;
        for (size_t page = 0; page < count;) {
            if (!extent->keep[page]) { ++page; continue; }
            size_t first = page++;
            while (page < count && extent->keep[page]) ++page;
            size_t offset = first * prime->page, length = (page-first)*prime->page;
            if (mprotect(extent->base + offset, length, PROT_READ | PROT_WRITE) != 0)
                return false;
            for (size_t at = offset; at < offset + length; at += prime->page)
                ((volatile uint8_t *)extent->base)[at] = 0;
            prime->mapped += length;
        }
    }
    return true;
}

static void *late_prime_run(void *opaque) {
    PrimedImage *prime = opaque;
    const uint64_t began = delta_ns();
    prime->extents = calloc(prime->count, sizeof *prime->extents);
    prime->valid = prime->extents && late_prime_read(prime) && late_prime_reserve(prime);
    fprintf(stderr, "LIVE_ENGINE_LANE_IMAGE_PRIME %d %zu %" PRIu64 "\n",
            prime->valid, prime->mapped, delta_ns()-began);
    return NULL;
}

static void late_prime(void) {
    PrimedImage *prime = &late_prime_image;
    if (prime->started) return;
    const char *plan = getenv("GOOSE_ENGINE_THREAD_PLAN");
    if (!plan) return;
    *prime = (PrimedImage){.count = (size_t)g_region_count,
                          .page = (size_t)sysconf(_SC_PAGESIZE),
                          .usable = gs_region_usable,
                          .reserved = gs_region_usable + gs_region_gap,
                          .path = plan};
    if (!prime->page || pthread_create(&prime->thread, NULL, late_prime_run, prime) != 0)
        return;
    prime->started = true;
}

static bool late_prime_join(void) {
    PrimedImage *prime = &late_prime_image;
    if (!prime->started) return false;
    const uint64_t began = delta_ns();
    SPARSE_REQUIRE(pthread_join(prime->thread, NULL) == 0);
    prime->started = false;
    fprintf(stderr, "LIVE_ENGINE_LANE_IMAGE_PRIME_JOIN %" PRIu64 "\n", delta_ns()-began);
    return prime->valid;
}

static uint8_t *late_prime_take(size_t slot, size_t usable, size_t bytes, uint8_t **keep) {
    PrimedImage *prime = &late_prime_image;
    if (!prime->valid || slot >= prime->count || usable != prime->usable)
        return NULL;
    PrimedExtent *extent = &prime->extents[slot];
    if (extent->bytes != bytes) return NULL;
    uint8_t *base = extent->base;
    *keep = extent->keep;
    *extent = (PrimedExtent){0};
    return base;
}
