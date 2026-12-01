/* Each input has a second consumer that only polls the readiness pipe.
   The ordered reader stays responsible for accepting or rejecting it. */
typedef struct {
    uint8_t *base;
    size_t used, capacity, width;
} AdoptionRegion;

typedef struct {
    const SparseExchange *packet;
    size_t extent;
    int index, ready, appends, cancel[2];
    pthread_t thread;
    bool started;
    const uint8_t *view;
    size_t input_pages, output_pages, errors;
    uint64_t elapsed;
} AdoptionPrep;

static AdoptionRegion adoption_regions[DELTA_TABLES];
static AdoptionPrep adoption_prep[2];
static bool adoption_input, adoption_output;

static size_t populate_adoption_output(const AdoptionPrep *work, size_t table,
                                       size_t budget, size_t *errors) {
    const AdoptionRegion *region = &adoption_regions[table];
    const SparseDiff *diff = &work->packet->tables[table];
    if (!region->base || diff->width != region->width || diff->worker_len <= 0 ||
        (uint64_t)diff->worker_len > region->capacity / region->width)
        return 0;
    size_t end = (size_t)diff->worker_len * region->width;
    if (end <= region->used) return 0;
    size_t growth = end - region->used;
    /* P has its own append cursors. Use the actual worker growth to
       size a bounded head start for preceding rows plus this receipt.
       Advice never changes a cursor or writes a checker value. */
    unsigned waves = 2 + (unsigned)work->index;
    size_t limit = region->capacity - region->used;
    end = region->used + (growth <= limit / waves ? waves * growth : limit);
    size_t first_page = region->used / native_page;
    size_t last_page = end / native_page;
    if (last_page <= first_page) return 0;
    size_t pages = last_page - first_page;
    if (pages > budget) pages = budget;
    if (madvise(region->base + first_page * native_page, pages * native_page,
                MADV_POPULATE_WRITE) == 0) return pages;
    ++*errors;
    return 0;
}

static void *prepare_adoption(void *argument) {
    AdoptionPrep *work = argument;
    struct pollfd waits[] = {{work->ready, POLLIN, 0}, {work->cancel[0], POLLIN, 0}};
    int status;
    do { status = poll(waits, 2, -1); } while (status < 0 && errno == EINTR);
    if (status <= 0 || waits[1].revents || !(waits[0].revents & POLLIN)) return NULL;
    uint64_t start = delta_ns();
    const SparseExchange *packet = work->packet;
    if (adoption_input) {
        for (size_t i = 0; i < sizeof packet->adoption_ranges / sizeof *packet->adoption_ranges; ++i) {
            size_t begin = packet->adoption_ranges[i][0];
            size_t end = packet->adoption_ranges[i][1];
            if (begin < end && end <= sizeof packet->data)
                work->input_pages += populate_read_pages(packet->data + begin, end - begin);
        }
        if (packet->shared_append_bytes && work->appends >= 0) {
            const uint8_t *view = mmap(NULL, work->extent, PROT_READ, MAP_SHARED, work->appends, 0);
            if (view != MAP_FAILED) {
                for (size_t table = 0; table < DELTA_TABLES; ++table) {
                    const SparseDiff *diff = &packet->tables[table];
                    if (diff->shared_offset <= work->extent &&
                        diff->shared_bytes <= work->extent - diff->shared_offset)
                        work->input_pages += populate_read_pages(view + diff->shared_offset,
                                                                diff->shared_bytes);
                }
                work->view = view;
            }
        }
    }
    if (adoption_output) {
        /* Prioritize the two widest live suffixes before the smaller
           checker tables. Cap physical preparation at 32 MiB per seal. */
        const size_t max_pages = (32u << 20) / native_page;
        for (size_t family = 0; family < 2; ++family) {
            for (size_t i = 0; i < DELTA_TABLES && work->output_pages < max_pages; ++i) {
                bool major = i == T_P_nodes || i == T_C_syntax_nodes;
                if (major != (family == 0)) continue;
                work->output_pages += populate_adoption_output(work, i,
                    max_pages - work->output_pages, &work->errors);
            }
        }
    }
    work->elapsed = delta_ns() - start;
    return NULL;
}

static void start_adoption_prep(int index, const SparseExchange *packet, int ready, int appends) {
    AdoptionPrep *work = &adoption_prep[index];
    int descriptor = dup(ready);
    if (descriptor < 0) return;
    *work = (AdoptionPrep){.packet = packet, .extent = append_file_size(), .index = index,
                          .ready = descriptor, .appends = appends};
    if (pipe(work->cancel) != 0) {
        close(descriptor);
        return;
    }
    if (pthread_create(&work->thread, NULL, prepare_adoption, work) == 0) {
        work->started = true;
    } else {
        close(work->cancel[0]);
        close(work->cancel[1]);
        close(descriptor);
    }
}

static void join_adoption_prep(AdoptionPrep *work, bool cancel) {
    if (!work->started) return;
    uint64_t start = delta_ns();
    if (cancel) close(work->cancel[1]);
    SPARSE_REQUIRE(pthread_join(work->thread, NULL) == 0);
    if (!cancel) close(work->cancel[1]);
    close(work->cancel[0]);
    close(work->ready);
    work->started = false;
    fprintf(stderr, "LIVE_ADOPTION_PREP %d %zu %zu %zu %" PRIu64 " %" PRIu64 "\n",
            work->index, work->input_pages, work->output_pages, work->errors,
            work->elapsed, delta_ns() - start);
}

static void discard_adoption_prep(void) {
    for (size_t i = 0; i < sizeof adoption_prep / sizeof *adoption_prep; ++i) {
        AdoptionPrep *work = &adoption_prep[i];
        join_adoption_prep(work, true);
        if (work->view) {
            SPARSE_REQUIRE(munmap((void *)work->view, work->extent) == 0);
            work->view = NULL;
        }
    }
}

static void begin_independent_adoption(GRef ref, const SparseExchange *second,
                                       int second_signal, int second_appends) {
    const char *mode = getenv("GOOSE_EARLY_ADOPTION");
    if (!mode || !independent_complete || prelude_only || three_checkpoints || !second ||
        ((const DeltaProgram *)g_address(ref))->P_jobs < 2) return;
    adoption_input = !strcmp(mode, "input") || !strcmp(mode, "both");
    adoption_output = !strcmp(mode, "output") || !strcmp(mode, "both");
    SPARSE_REQUIRE(adoption_input || adoption_output);
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        const SparseBefore *before = &sparse_before[i];
        GArray a = before->array;
        if (!a.len || !before->watch || !before->width || !a.region ||
            a.data != a.region->entry || a.data != a.region->base ||
            (uintptr_t)a.data % native_page) continue;
        adoption_regions[i] = (AdoptionRegion){a.data,
            (size_t)a.len * (size_t)before->width, a.region->usable, (size_t)before->width};
    }
    SPARSE_REQUIRE(atexit(discard_adoption_prep) == 0);
    start_adoption_prep(0, native_shared, native_signals[0], append_fd);
    start_adoption_prep(1, second, second_signal, second_appends);
}
