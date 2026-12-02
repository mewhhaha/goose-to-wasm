/* Prepare an empty packed first-worker image at driver entry. The
   ordinary launch still sizes and copies its exact live windows. */
static struct {
    pthread_t thread;
    bool started, ready;
    int fd;
    uint8_t *view;
    size_t bytes;
} first_image = {.fd = -1};

static void first_image_dispose(void) {
    if (first_image.started) {
        SPARSE_REQUIRE(pthread_join(first_image.thread, NULL) == 0);
        first_image.started = false;
    }
    if (first_image.view) {
        SPARSE_REQUIRE(munmap(first_image.view, first_image.bytes) == 0);
        first_image.view = NULL;
    }
    if (first_image.fd >= 0) {
        SPARSE_REQUIRE(close(first_image.fd) == 0);
        first_image.fd = -1;
    }
}

static void *first_image_prepare(void *unused) {
    (void)unused;
    uint64_t start = delta_ns();
    long page = sysconf(_SC_PAGESIZE);
    int fd = memfd_create("goose-prepared-first", MFD_CLOEXEC);
    if (page > 0 && fd >= 0 && ftruncate(fd, (off_t)first_image.bytes) == 0) {
        void *view = mmap(NULL, first_image.bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        if (view != MAP_FAILED) {
            if (madvise(view, first_image.bytes, MADV_DONTFORK) == 0) {
                (void)madvise(view, first_image.bytes, MADV_HUGEPAGE);
                for (size_t offset = 0; offset < first_image.bytes; offset += (size_t)page)
                    ((volatile uint8_t *)view)[offset] = 0;
                first_image.fd = fd;
                first_image.view = view;
                fd = -1;
            } else {
                SPARSE_REQUIRE(munmap(view, first_image.bytes) == 0);
            }
        }
    }
    if (fd >= 0) SPARSE_REQUIRE(close(fd) == 0);
    fprintf(stderr, "LIVE_FIRST_IMAGE_READY %d %zu %" PRIu64 "\n",
            first_image.view != NULL, first_image.bytes, delta_ns() - start);
    __atomic_store_n(&first_image.ready, true, __ATOMIC_RELEASE);
    return NULL;
}

static void first_image_start(void) {
    const char *limit = getenv("GOOSE_FIRST_SNAPSHOT_IMAGE_MIB");
    if (!limit || first_image.started) return;
    char *end;
    unsigned long mib = strtoul(limit, &end, 10);
    if (end == limit || *end || mib < 8 || mib > 256) return;
    first_image.bytes = (size_t)mib << 20;
    if (pthread_create(&first_image.thread, NULL, first_image_prepare, NULL) == 0) {
        first_image.started = true;
        SPARSE_REQUIRE(atexit(first_image_dispose) == 0);
    }
}

static uint8_t *first_image_take(size_t bytes, int *fd) {
    if (!first_image.started) return NULL;
    uint64_t start = delta_ns();
    if (!__atomic_load_n(&first_image.ready, __ATOMIC_ACQUIRE)) {
        fprintf(stderr, "LIVE_FIRST_IMAGE_USE 0 %zu %zu 0\n", bytes, first_image.bytes);
        return NULL;
    }
    SPARSE_REQUIRE(pthread_join(first_image.thread, NULL) == 0);
    first_image.started = false;
    if (!first_image.view || bytes > first_image.bytes || madvise(first_image.view, bytes, MADV_DOFORK) != 0) {
        fprintf(stderr, "LIVE_FIRST_IMAGE_USE 0 %zu %zu %" PRIu64 "\n",
                bytes, first_image.bytes, delta_ns() - start);
        first_image_dispose();
        return NULL;
    }
    uint8_t *view = first_image.view;
    if (bytes < first_image.bytes)
        SPARSE_REQUIRE(munmap(view + bytes, first_image.bytes - bytes) == 0);
    *fd = first_image.fd;
    first_image.fd = -1;
    first_image.view = NULL;
    fprintf(stderr, "LIVE_FIRST_IMAGE_USE 1 %zu %zu %" PRIu64 "\n",
            bytes, first_image.bytes, delta_ns() - start);
    return view;
}
