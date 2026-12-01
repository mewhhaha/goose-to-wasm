/* One file contains table-relative addresses, so ASLR and huge-page
 * boundaries can change the live windows without invalidating the offsets. */
typedef struct {
    size_t first, pages;
} PairImageTable;

static PairImageTable pair_image_tables[DELTA_TABLES];
static pthread_t pair_image_thread;
static bool pair_image_started;
static int pair_image_fd = -1;
static int pair_image_mode;
static size_t pair_image_pages;

static bool pair_image_read(FILE *plan, size_t page) {
    char tag;
    int fields;
    size_t max_pages = (size_t)INT64_MAX / page;
    size_t a, b;
    PairImageTable *table = NULL;
    while ((fields = fscanf(plan, " %c %zu %zu", &tag, &a, &b)) == 3) {
        if (tag == 'T') {
            if (a >= DELTA_TABLES || pair_image_tables[a].pages ||
                !b || b > max_pages - pair_image_pages) return false;
            table = &pair_image_tables[a];
            *table = (PairImageTable){pair_image_pages, b};
            pair_image_pages += b;
        } else if (tag != 'R' && tag != 'W') return false;
        else if (!table || a >= b || b > table->pages) return false;
    }
    return fields == EOF && !ferror(plan) && pair_image_pages;
}

static bool pair_image_prefault(FILE *plan, int fd, size_t page, size_t *written) {
    size_t at = 0, a, b;
    char tag;
    int fields;
    uint8_t *map = NULL;
    if (pair_image_mode == 2) {
        void *view = mmap(NULL, pair_image_pages * page, PROT_READ | PROT_WRITE,
                          MAP_SHARED, fd, 0);
        if (view == MAP_FAILED) return false;
        map = view;
    }
    rewind(plan);
    bool ok = true;
    while ((fields = fscanf(plan, " %c %zu %zu", &tag, &a, &b)) == 3) {
        if (tag == 'T') at = pair_image_tables[a].first;
        else if (tag == 'R') {
            size_t first = (at + a) * page;
            size_t bytes = (b - a) * page;
            if (map) {
                for (size_t offset = first; offset < first + bytes; offset += page)
                    ((volatile uint8_t *)map)[offset] = 0;
            } else if (fallocate(fd, 0, (off_t)first, (off_t)bytes) != 0) {
                ok = false;
                break;
            }
            *written += b - a;
        }
    }
    if (map) SPARSE_REQUIRE(munmap(map, pair_image_pages * page) == 0);
    return ok && fields == EOF && !ferror(plan);
}

static void *pair_image_prepare(void *argument) {
    uint64_t start = delta_ns();
    FILE *plan = fopen(argument, "r");
    long page = sysconf(_SC_PAGESIZE);
    int fd = -1;
    size_t written = 0;
    if (plan && page > 0 && pair_image_read(plan, (size_t)page)) {
        fd = memfd_create("goose-prepared-pair", MFD_CLOEXEC);
        if (fd >= 0 && (ftruncate(fd, (off_t)(pair_image_pages * (size_t)page)) != 0 ||
            !pair_image_prefault(plan, fd, (size_t)page, &written))) {
            close(fd);
            fd = -1;
        }
    }
    if (plan) fclose(plan);
    pair_image_fd = fd;
    fprintf(stderr, "LIVE_PAIR_PREPARED %d %zu %zu %" PRIu64 "\n",
            fd >= 0, pair_image_pages, written, delta_ns() - start);
    return NULL;
}

static void pair_image_dispose(void) {
    if (pair_image_started) {
        SPARSE_REQUIRE(pthread_join(pair_image_thread, NULL) == 0);
        pair_image_started = false;
    }
    if (pair_image_fd >= 0) {
        SPARSE_REQUIRE(close(pair_image_fd) == 0);
        pair_image_fd = -1;
    }
}

static void pair_image_start(void) {
    const char *mode = getenv("GOOSE_EARLY_PAIR_IMAGE");
    const char *plan = getenv("GOOSE_EARLY_STREAM_PLAN");
    if (!plan || !mode) return;
    if (!strcmp(mode, "fallocate")) pair_image_mode = 1;
    else if (!strcmp(mode, "touch")) pair_image_mode = 2;
    else return;
    if (pthread_create(&pair_image_thread, NULL, pair_image_prepare, (void *)plan) == 0) {
        pair_image_started = true;
        SPARSE_REQUIRE(atexit(pair_image_dispose) == 0);
    }
}

static bool pair_image_use(void) {
    if (!pair_image_started) return false;
    uint64_t start = delta_ns();
    SPARSE_REQUIRE(pthread_join(pair_image_thread, NULL) == 0);
    pair_image_started = false;
    bool valid = pair_image_fd >= 0;
    for (size_t i = 0; valid && i < inherited_hole_count; ++i) {
        const InheritedHole *h = &inherited_holes[i];
        if (!h->populated || h->installed) continue;
        const SparseReplica *r = &worker_replica[h->table];
        const PairImageTable t = pair_image_tables[h->table];
        const uintptr_t address = (uintptr_t)h->address;
        valid = r->pages == t.pages && address >= r->original &&
                address - r->original <= r->pages * native_page &&
                h->bytes <= r->pages * native_page - (address - r->original);
    }
    fprintf(stderr, "LIVE_PAIR_IMAGE_USED %d %" PRIu64 "\n", valid, delta_ns() - start);
    if (!valid) {
        pair_image_dispose();
        return false;
    }
    launch_mirror_fd = pair_image_fd;
    pair_image_fd = -1;
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        InheritedHole *h = &inherited_holes[i];
        const SparseReplica *r = &worker_replica[h->table];
        const PairImageTable t = pair_image_tables[h->table];
        if (h->populated && !h->installed)
            h->mirror_offset = t.first * native_page + ((uintptr_t)h->address - r->original);
    }
    return true;
}
