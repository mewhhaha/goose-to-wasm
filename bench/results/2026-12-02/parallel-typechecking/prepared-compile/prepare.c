/* Reserve the snapshot's storage from a recorded layout. No live checker
   bytes are read until checkout_file copies the ordered image. */
typedef struct {
    size_t slot, usable, bytes, offset;
    uint8_t *view;
} CheckoutPrimeExtent;

typedef struct {
    size_t offset, bytes;
} CheckoutPrimeBlock;

typedef struct {
    const char *path;
    size_t page, size, gap, extent_count, block_count;
    uint64_t began;
    CheckoutPrimeExtent *extents;
    CheckoutPrimeBlock *blocks;
    int fd;
    uint8_t *dest;
    pthread_t thread;
    bool started, ready, views;
} CheckoutPrime;

static CheckoutPrime checkout_prime = {.fd = -1};

static void checkout_prime_dispose(void) {
    CheckoutPrime *prime = &checkout_prime;
    if (prime->dest) SPARSE_REQUIRE(munmap(prime->dest, prime->size) == 0);
    if (prime->fd >= 0) SPARSE_REQUIRE(close(prime->fd) == 0);
    for (size_t i = 0; prime->extents && i < prime->extent_count; ++i) {
        CheckoutPrimeExtent *extent = &prime->extents[i];
        if (extent->view)
            SPARSE_REQUIRE(munmap(extent->view, extent->usable + prime->gap) == 0);
    }
    free(prime->extents);
    free(prime->blocks);
    *prime = (CheckoutPrime){.fd = -1};
}

static bool checkout_prime_layout(CheckoutPrime *prime, FILE *file) {
    if (fscanf(file, " H %zu %zu %zu", &prime->size, &prime->extent_count,
               &prime->block_count) != 3 || !prime->size || prime->size > INT64_MAX ||
        prime->size % prime->page || !prime->extent_count || prime->extent_count > 256 ||
        !prime->block_count || prime->block_count > prime->size/prime->page)
        return false;
    prime->extents = calloc(prime->extent_count, sizeof *prime->extents);
    prime->blocks = calloc(prime->block_count, sizeof *prime->blocks);
    if (!prime->extents || !prime->blocks) return false;
    size_t end = 0;
    for (size_t i = 0; i < prime->extent_count; ++i) {
        CheckoutPrimeExtent *extent = &prime->extents[i];
        if (fscanf(file, " E %zu %zu %zu %zu", &extent->slot, &extent->usable,
                   &extent->bytes, &extent->offset) != 4 || extent->offset != end ||
            !extent->usable || extent->usable > SIZE_MAX - prime->gap ||
            extent->usable % prime->page || extent->bytes % prime->page ||
            extent->bytes > extent->usable || extent->bytes > prime->size-end)
            return false;
        end += extent->bytes;
    }
    if (end != prime->size) return false;
    size_t extent_index = 0;
    end = 0;
    for (size_t i = 0; i < prime->block_count; ++i) {
        CheckoutPrimeBlock *block = &prime->blocks[i];
        if (fscanf(file, " R %zu %zu", &block->offset, &block->bytes) != 2 ||
            block->offset < end || block->offset >= prime->size || !block->bytes ||
            block->offset % prime->page || block->bytes % prime->page ||
            block->bytes > prime->size-block->offset)
            return false;
        while (extent_index < prime->extent_count &&
               block->offset >= prime->extents[extent_index].offset + prime->extents[extent_index].bytes)
            ++extent_index;
        if (extent_index == prime->extent_count) return false;
        const CheckoutPrimeExtent *extent = &prime->extents[extent_index];
        end = block->offset + block->bytes;
        if (end > extent->offset + extent->bytes) return false;
    }
    char extra;
    return fscanf(file, " %c", &extra) == EOF && !ferror(file);
}

static bool checkout_prime_views(CheckoutPrime *prime) {
    size_t block = 0;
    for (size_t i = 0; i < prime->extent_count; ++i) {
        CheckoutPrimeExtent *extent = &prime->extents[i];
        extent->view = gs_os_reserve(extent->usable, extent->usable + prime->gap);
        if (!extent->view) return false;
        if (!extent->bytes) continue;
        if (mmap(extent->view, extent->bytes, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_FIXED, prime->fd, (off_t)extent->offset) != extent->view)
            return false;
        size_t pos = extent->offset, end = pos + extent->bytes;
        while (block < prime->block_count && prime->blocks[block].offset < end) {
            CheckoutPrimeBlock *copy = &prime->blocks[block++];
            if (copy->offset > pos &&
                mprotect(extent->view + (pos - extent->offset), copy->offset-pos, PROT_NONE) != 0)
                return false;
            pos = copy->offset + copy->bytes;
        }
        if (pos < end && mprotect(extent->view + (pos - extent->offset), end-pos, PROT_NONE) != 0)
            return false;
    }
    return true;
}

static void *checkout_prime_run(void *argument) {
    CheckoutPrime *prime = argument;
    const uint64_t began = delta_ns();
    size_t copied = 0;
    FILE *file = fopen(prime->path, "r");
    if (!file) goto done;
    const bool layout = checkout_prime_layout(prime, file);
    SPARSE_REQUIRE(fclose(file) == 0);
    if (!layout) goto done;
    prime->fd = memfd_create("goose-prepared-checker", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (prime->fd < 0 || ftruncate(prime->fd, (off_t)prime->size) != 0) goto done;
    uint8_t *dest = mmap(NULL, prime->size, PROT_READ | PROT_WRITE, MAP_SHARED, prime->fd, 0);
    if (dest == MAP_FAILED) goto done;
    prime->dest = dest;
    for (size_t i = 0; i < prime->block_count; ++i) {
        const CheckoutPrimeBlock *block = &prime->blocks[i];
        for (size_t at = block->offset; at < block->offset + block->bytes; at += prime->page)
            ((volatile uint8_t *)dest)[at] = 0;
        copied += block->bytes;
    }
    prime->ready = !prime->views || checkout_prime_views(prime);
done:
    fprintf(stderr, "LIVE_CHECKOUT_PRIME %d %zu %" PRIu64 "\n", prime->ready, copied, delta_ns()-began);
    return NULL;
}

static void checkout_prime_start(void) {
    CheckoutPrime *prime = &checkout_prime;
    if (prime->started) return;
    const char *path = getenv("GOOSE_COMPILE_PRIVATE_PRIME");
    if (!path) return;
    const long page = sysconf(_SC_PAGESIZE);
    if (page <= 0) return;
    *prime = (CheckoutPrime){.fd = -1, .path = path, .page = (size_t)page,
                             .gap = gs_region_gap, .began = delta_ns(),
                             .views = getenv("GOOSE_COMPILE_PRIVATE_PRIME_VIEWS") != NULL};
    if (pthread_create(&prime->thread, NULL, checkout_prime_run, prime) == 0)
        prime->started = true;
}

static void checkout_prime_join(void) {
    CheckoutPrime *prime = &checkout_prime;
    if (!prime->started) return;
    const uint64_t began = delta_ns();
    fprintf(stderr, "LIVE_CHECKOUT_PRIME_LEAD %" PRIu64 "\n", began-prime->began);
    SPARSE_REQUIRE(pthread_join(prime->thread, NULL) == 0);
    prime->started = false;
    if (prime->page != native_page) prime->ready = false;
    fprintf(stderr, "LIVE_CHECKOUT_PRIME_WAIT %" PRIu64 "\n", delta_ns()-began);
}

static uint8_t *checkout_prime_take(size_t slot, size_t usable, size_t bytes, size_t offset) {
    CheckoutPrime *prime = &checkout_prime;
    if (!prime->ready || !prime->views) return NULL;
    for (size_t i = 0; i < prime->extent_count; ++i) {
        CheckoutPrimeExtent *extent = &prime->extents[i];
        if (extent->slot == slot && extent->usable == usable && extent->bytes == bytes &&
            extent->offset == offset) {
            uint8_t *view = extent->view;
            extent->view = NULL;
            return view;
        }
    }
    return NULL;
}
