/* The coordinator keeps its ordinary arenas. Private images use the existing
   checker table layout and the frozen transfer receipts at ordered demand. */
typedef struct {
    size_t slot, bytes;
    const uint8_t *source;
    uint8_t *pages;
} CheckoutExtent;

typedef struct {
    void *record;
    size_t offset;
} CheckoutField;

typedef struct {
    DeltaProgram program;
    DeltaChecker checker;
    GArray *headers;
    GRef *original_headers;
    GRegion *regions;
    gs_region *registry;
    size_t region_capacity, registry_capacity, registry_count;
    CheckoutExtent *extents;
    size_t extent_count, bytes, copied, field_count;
    int64_t base;
    bool trace;
    pthread_t thread;
    int status;
} Checkout;

static Checkout late_image;
static bool late_started;
static GS_TLS Checkout *late_worker;
static GS_TLS sigjmp_buf *late_return;
static size_t late_page;

static int late_fault(uintptr_t address) {
    Checkout *task = late_worker;
    if (!task || !late_return) return false;
    for (size_t i = 0; i < task->extent_count; ++i) {
        CheckoutExtent *extent = &task->extents[i];
        uintptr_t base = (uintptr_t)task->regions[extent->slot].base;
        uintptr_t offset = address - base;
        if (offset >= extent->bytes || !extent->pages) continue;
        size_t page = offset / late_page;
        if (extent->pages[page]) return false;
        if (!task->trace) {
            report_sparse_hole(extent->slot, page);
            siglongjmp(*late_return, 96);
        }
        if (mprotect((void *)(base + page*late_page), late_page,
                     PROT_READ | PROT_WRITE) != 0)
            siglongjmp(*late_return, 95);
        extent->pages[page] = 1;
        return true;
    }
    return false;
}

static bool checkout_map_extent(Checkout *task, const GRegion *old, size_t slot,
                                size_t bytes, size_t *total) {
    if (!old->base || old->free_mode || old->freelist || old->free_count ||
        bytes > old->usable || old->usable > SIZE_MAX - gs_region_gap ||
        bytes > SIZE_MAX - *total)
        return false;
    const size_t reserved = old->usable + gs_region_gap;
    uint8_t *view = gs_os_reserve(old->usable, reserved);
    if (!view) return false;
    SPARSE_REQUIRE(task->registry_count < task->registry_capacity);
    GRegion *region = &task->regions[slot];
    *region = *old;
    region->base = view;
    region->stack.top = view + (old->stack.top - old->base);
    region->entry = old->entry ? view + (old->entry - old->base) : NULL;
    task->registry[task->registry_count++] =
        (gs_region){.base = view, .usable = old->usable, .size = reserved,
                    .stack = &region->stack, .committed = view + bytes};
    task->extents[task->extent_count++] =
        (CheckoutExtent){.slot = slot, .bytes = bytes, .source = old->base};
    *total += bytes;
    return true;
}

CHECKOUT_HEADERS_IMPLEMENTATION

static void late_dispose(Checkout *task) {
    for (size_t i = 0; i < task->registry_count; ++i)
        gs_release_region(&task->registry[i]);
    for (size_t i = 0; i < task->extent_count; ++i)
        free(task->extents[i].pages);
    free(task->registry);
    g_private_free(task->regions);
    free(task->headers);
    free(task->original_headers);
    free(task->extents);
    memset(task, 0, sizeof *task);
}

static bool late_plan(Checkout *task) {
    const char *path = getenv("GOOSE_ENGINE_THREAD_PLAN");
    if (!path) return true;
    FILE *file = fopen(path, "r");
    if (!file) return false;
    CheckoutExtent *selected = NULL;
    size_t first, end;
    char tag;
    int scanned;
    bool valid = true;
    while ((scanned = fscanf(file, " %c %zu %zu", &tag, &first, &end)) == 3) {
        if (tag == 'T') {
            selected = NULL;
            for (size_t i = 0; i < task->extent_count; ++i)
                if (task->extents[i].slot == first) selected = &task->extents[i];
            if (!selected || selected->pages || !end || selected->bytes / late_page != end) {
                valid = false;
                break;
            }
            selected->pages = calloc(end, 1);
            SPARSE_REQUIRE(selected->pages);
        } else if (tag == 'R' && selected && first < end && end <= selected->bytes / late_page) {
            memset(selected->pages + first, 1, end-first);
        } else {
            valid = false;
            break;
        }
    }
    valid &= scanned == EOF && !ferror(file);
    SPARSE_REQUIRE(fclose(file) == 0);
    return valid;
}

static bool late_copy(Checkout *task) {
    for (size_t i = 0; i < task->extent_count; ++i) {
        CheckoutExtent *extent = &task->extents[i];
        uint8_t *base = task->regions[extent->slot].base;
        size_t count = extent->bytes / late_page;
        if (extent->pages && mprotect(base, extent->bytes, PROT_NONE) != 0) return false;
        for (size_t page = 0; page < count;) {
            if (extent->pages && !extent->pages[page]) { ++page; continue; }
            size_t first = page++;
            while (page < count && (!extent->pages || extent->pages[page])) ++page;
            size_t offset = first * late_page, length = (page-first)*late_page;
            if (mprotect(base + offset, length, PROT_READ | PROT_WRITE) != 0) return false;
            memcpy(base + offset, extent->source + offset, length);
            task->copied += length;
        }
        if (task->trace && count) {
            SPARSE_REQUIRE(!extent->pages);
            extent->pages = calloc(count, 1);
            SPARSE_REQUIRE(extent->pages);
            if (mprotect(base, extent->bytes, PROT_NONE) != 0) return false;
        }
    }
    return true;
}

static void late_log_pages(const Checkout *task) {
    for (size_t i = 0; i < task->extent_count; ++i) {
        const CheckoutExtent *extent = &task->extents[i];
        size_t count = extent->bytes / late_page;
        if (!count) continue;
        fprintf(stderr, "LIVE_ENGINE_LANE_IMAGE_REGION %zu %zu\n", extent->slot, count);
        for (size_t page = 0; page < count;) {
            if (!extent->pages[page]) { ++page; continue; }
            size_t first = page++;
            while (page < count && extent->pages[page]) ++page;
            fprintf(stderr, "LIVE_ENGINE_LANE_IMAGE_TOUCH %zu %zu %zu\n", extent->slot, first, page);
        }
    }
}

static void *late_check(void *argument) {
    Checkout *task = argument;
    gs_native_stack_init();
    g_stack_check_init();
    g_regions = task->regions;
    g_region_count = (int64_t)task->region_capacity;
    gs_regions = task->registry;
    gs_regions_cap = (long)task->registry_capacity;
    gs_nregions = (long)task->registry_count;
    lease_active = 1;
    late_worker = task;
    sigjmp_buf resume;
    const int code = sigsetjmp(resume, 1);
    if (!code) {
        late_return = &resume;
        engine_lane_check_worker(task->base, g_ref(&task->program), g_ref(&task->checker));
    }
    late_return = NULL;
    late_worker = NULL;
    task->status = code == 1 ? 0 : code;
    task->registry_count = (size_t)gs_nregions;
    while (g_allocations) {
        GAllocation *a = g_allocations;
        g_allocations = a->next;
        free(a->data);
        free(a);
    }
    gs_native_stack_free();
    return NULL;
}

static bool late_start(int64_t base, GRef p, GRef c) {
    const uint64_t began = delta_ns();
    Checkout *task = &late_image;
    *task = (Checkout){.base = base, .trace = getenv("GOOSE_ENGINE_THREAD_TRACE") != NULL};
    late_page = (size_t)sysconf(_SC_PAGESIZE);
    SPARSE_REQUIRE(late_page && !(late_page & (late_page-1)));
    native_page = late_page;
    memcpy(&task->program, g_address(p), sizeof task->program);
    memcpy(&task->checker, g_address(c), sizeof task->checker);
    task->region_capacity = (size_t)g_region_count;
    task->registry_capacity = (size_t)gs_regions_cap;
    task->regions = g_private_alloc(task->region_capacity + 1, sizeof *task->regions);
    task->registry = calloc(task->registry_capacity, sizeof *task->registry);
    SPARSE_REQUIRE(task->regions && task->registry);
    CHECKOUT_FIELDS(fields, &task->program, &task->checker);
    if (!checkout_headers(task, fields, sizeof fields / sizeof *fields) ||
        !late_plan(task) || !late_copy(task) ||
        pthread_create(&task->thread, NULL, late_check, task) != 0) {
        late_dispose(task);
        return false;
    }
    late_started = true;
    fprintf(stderr, "LIVE_ENGINE_LANE_THREAD_START %zu %zu %zu %" PRIu64 "\n",
            task->extent_count, task->bytes, task->copied, delta_ns()-began);
    return true;
}

static void late_finish(void) {
    if (!late_started) return;
    SPARSE_REQUIRE(pthread_join(late_image.thread, NULL) == 0);
    late_started = false;
    const uint64_t began = delta_ns();
    if (late_image.trace) late_log_pages(&late_image);
    fprintf(stderr, "LIVE_ENGINE_LANE_EXIT %d 0\n", late_image.status);
    late_dispose(&late_image);
    fprintf(stderr, "LIVE_ENGINE_LANE_THREAD_RELEASE %" PRIu64 "\n", delta_ns()-began);
}
