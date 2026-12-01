/* Private data-stack and table headers for the standalone early checker. */
typedef struct {
    size_t slot, bytes, offset;
    const uint8_t *source;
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
    size_t extent_count, bytes;
    const uint8_t *launch_bytes;
    size_t field_count;
    int64_t base, target;
    LeaseCheck check;
    SparseBefore tables[DELTA_TABLES];
    pthread_t thread;
    bool started;
    int result;
} Checkout;

static Checkout checkout;
static GS_TLS jmp_buf *checkout_failure;

static void checkout_reject(int code) {
    if (checkout_failure) longjmp(*checkout_failure, code);
    _exit(code);
}

static bool checkout_map_extent(Checkout *task, const GRegion *old, size_t slot,
                                size_t bytes, size_t *file_at) {
    if (!old->base || old->free_mode || old->freelist || old->free_count ||
        bytes > old->usable || old->usable > SIZE_MAX - gs_region_gap ||
        bytes > SIZE_MAX - *file_at)
        return false;
    /* Growable arrays keep their existing guard gap and append reservation. */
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
                    .stack = &region->stack, .committed = view};
    task->extents[task->extent_count++] =
        (CheckoutExtent){slot, bytes, *file_at, old->base};
    *file_at += bytes;
    return true;
}

typedef struct {
    Checkout *task;
    uint8_t *dest;
    size_t next;
    size_t count;
    struct CheckoutBlock {
        const uint8_t *source;
        size_t offset, bytes;
    } *blocks;
} CheckoutCopy;

static void *checkout_copy_blocks(void *opaque) {
    CheckoutCopy *copy = opaque;
    for (;;) {
        size_t i = __atomic_fetch_add(&copy->next, 1, __ATOMIC_RELAXED);
        if (i >= copy->count) return NULL;
        const struct CheckoutBlock *b = &copy->blocks[i];
        memcpy(copy->dest + b->offset, b->source, b->bytes);
    }
}

static bool checkout_file(Checkout *task, int jobs) {
    int fd = memfd_create("goose-private-checker", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (fd < 0) return false;
    if (!task->bytes || task->bytes > INT64_MAX || ftruncate(fd, (off_t)task->bytes) != 0) {
        close(fd);
        return false;
    }
    uint8_t *dest = mmap(NULL, task->bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (dest == MAP_FAILED) {
        close(fd);
        return false;
    }

    const size_t block_bytes = 2 * 1024 * 1024;
    CheckoutCopy copy = {.task = task, .dest = dest};
    copy.blocks = calloc(task->extent_count + task->bytes / block_bytes, sizeof *copy.blocks);
    SPARSE_REQUIRE(copy.blocks);
    for (size_t i = 0; i < task->extent_count; i++) {
        const CheckoutExtent *extent = &task->extents[i];
        for (size_t offset = 0; offset < extent->bytes;) {
            size_t remaining = extent->bytes - offset;
            size_t bytes = remaining < block_bytes ? remaining : block_bytes;
            copy.blocks[copy.count++] = (struct CheckoutBlock){
                extent->source + offset, extent->offset + offset, bytes,
            };
            offset += bytes;
        }
    }
    pthread_t helpers[3];
    size_t started = 0;
    while (started < 3 && started + 1 < (size_t)jobs &&
           pthread_create(&helpers[started], NULL, checkout_copy_blocks, &copy) == 0)
        started++;
    checkout_copy_blocks(&copy);
    for (size_t i = 0; i < started; i++) SPARSE_REQUIRE(pthread_join(helpers[i], NULL) == 0);
    free(copy.blocks);
    SPARSE_REQUIRE(munmap(dest, task->bytes) == 0);

    bool ok = fcntl(fd, F_ADD_SEALS, F_SEAL_WRITE | F_SEAL_GROW | F_SEAL_SHRINK) == 0;
    if (ok) {
        void *launch = mmap(NULL, task->bytes, PROT_READ, MAP_SHARED, fd, 0);
        if (launch == MAP_FAILED) ok = false;
        else task->launch_bytes = launch;
    }
    for (size_t i = 0; ok && i < task->extent_count; i++) {
        const CheckoutExtent *extent = &task->extents[i];
        if (!extent->bytes) continue;
        void *base = task->regions[extent->slot].base;
        ok = mmap(base, extent->bytes, PROT_READ | PROT_WRITE,
                  MAP_PRIVATE | MAP_FIXED, fd, (off_t)extent->offset) == base;
    }
    SPARSE_REQUIRE(close(fd) == 0);
    return ok;
}

static void checkout_dispose(Checkout *task) {
    if (task->launch_bytes) SPARSE_REQUIRE(munmap((void *)task->launch_bytes, task->bytes) == 0);
    for (size_t i = 0; i < task->registry_count; i++)
        gs_release_region(&task->registry[i]);
    for (size_t i = 0; i < DELTA_TABLES; i++) free((void *)task->tables[i].mirror);
    free(task->registry);
    g_private_free(task->regions);
    free(task->headers);
    free(task->original_headers);
    free(task->extents);
    memset(task, 0, sizeof *task);
}

static bool checkout_headers(Checkout *task, CheckoutField fields[], size_t count) {
    task->field_count = count;
    task->headers = calloc(count, sizeof *task->headers);
    task->original_headers = calloc(count, sizeof *task->original_headers);
    task->extents = calloc(count, sizeof *task->extents);
    SPARSE_REQUIRE(task->headers && task->original_headers && task->extents);
    for (size_t i = 0; i < count; i++) {
        const CheckoutField *field = &fields[i];
        uint8_t *address = (uint8_t *)field->record + field->offset;
        GRef original;
        memcpy(&original, address, sizeof original);
        task->original_headers[i] = original;
        if (!original) continue;
        /* Preserve aliases between two fields of the checker state. */
        size_t previous = 0;
        while (previous < i && task->original_headers[previous] != original) previous++;
        if (previous == i) {
            GArray header;
            memcpy(&header, g_address(original), sizeof header);
            const uintptr_t start = (uintptr_t)g_regions;
            const uintptr_t region = (uintptr_t)header.region;
            if (region < start || (region - start) % sizeof(GRegion) ||
                (region - start) / sizeof(GRegion) >= task->region_capacity || header.len < 0)
                return false;
            const size_t slot = (region - start) / sizeof(GRegion);
            const GRegion *old = header.region;
            GRegion *now = &task->regions[slot];
            if (old->base) {
                if (!now->base) {
                    if (old->stack.top < old->base ||
                        (size_t)(old->stack.top - old->base) > old->usable)
                        return false;
                    size_t live = (size_t)(old->stack.top - old->base);
                    size_t bytes = (live + native_page - 1) & ~(native_page - 1);
                    if (!checkout_map_extent(task, old, slot, bytes, &task->bytes)) return false;
                }
                if (header.data != &g_empty_byte) {
                    if (header.data < old->base || (size_t)(header.data - old->base) > old->usable)
                        return false;
                    header.data = now->base + (header.data - old->base);
                }
            } else if (header.len || header.data != &g_empty_byte) {
                return false;
            }
            header.region = now;
            task->headers[i] = header;
        }
        GRef local = g_ref(&task->headers[previous]);
        memcpy(address, &local, sizeof local);
    }
    return true;
}

static bool checkout_snapshot(Checkout *task, GRef p, GRef c) {
    memcpy(&task->program, g_address(p), sizeof task->program);
    memcpy(&task->checker, g_address(c), sizeof task->checker);
    task->region_capacity = (size_t)g_region_count;
    task->registry_capacity = (size_t)gs_regions_cap;
    task->regions = g_private_alloc(task->region_capacity + 1, sizeof *task->regions);
    task->registry = calloc(task->registry_capacity, sizeof *task->registry);
    SPARSE_REQUIRE(task->regions && task->registry);
    CHECKOUT_FIELDS(fields, &task->program, &task->checker);
    if (!checkout_headers(task, fields, sizeof fields / sizeof *fields) ||
        !checkout_file(task, (int)task->program.P_jobs))
        return false;

    for (size_t i = 0; i < DELTA_TABLES; i++) {
        SparseBefore table = sparse_before[i];
        table.array = sparse_array(&task->program, &task->checker, i);
        if (table.watch) {
            const uintptr_t begin = (uintptr_t)table.array.data;
            const uintptr_t end = begin + (size_t)table.watch * (size_t)table.width;
            table.first = begin & ~(native_page - 1);
            table.limit = (end + native_page - 1) & ~(native_page - 1);
            size_t extent = 0;
            const size_t slot = (size_t)(table.array.region - task->regions);
            while (extent < task->extent_count && task->extents[extent].slot != slot) extent++;
            if (extent == task->extent_count) return false;
            const CheckoutExtent *image = &task->extents[extent];
            const uintptr_t allocation = (uintptr_t)table.array.region->base;
            if (table.first < allocation || table.limit - allocation > image->bytes) return false;
            const size_t pages = (table.limit - table.first) / native_page;
            table.mirror = calloc(pages, sizeof *table.mirror);
            SPARSE_REQUIRE(table.mirror);
            const uint8_t *start = task->launch_bytes + image->offset + (table.first - allocation);
            for (size_t page = 0; page < pages; page++)
                table.mirror[page] = start + page * native_page;
        }
        task->tables[i] = table;
    }
    return true;
}

static void checkout_packet_headers(Checkout *task) {
    CHECKOUT_FIELDS(fields, &native_shared->p, &native_shared->c);
    SPARSE_REQUIRE(task->field_count == sizeof fields / sizeof *fields);
    for (size_t i = 0; i < task->field_count; i++) {
        const CheckoutField *field = &fields[i];
        memcpy((uint8_t *)field->record + field->offset, &task->original_headers[i], sizeof(GRef));
    }
}

static void *checkout_run(void *opaque) {
    Checkout *task = opaque;
    gs_native_stack_init();
    g_stack_check_init();
    g_regions = task->regions;
    g_region_count = (int64_t)task->region_capacity;
    gs_regions = task->registry;
    gs_regions_cap = (long)task->registry_capacity;
    gs_nregions = (long)task->registry_count;
    lease_active = 1;
    delta_child = 1;
    GRef p = g_ref(&task->program), c = g_ref(&task->checker);
    owned_side = WORKER;
    set_owner_cursors(p, c);
    sparse_thread_before = &task->tables;
    native_shared->protection_start = native_shared->work_start = delta_ns();
    jmp_buf failed;
    checkout_failure = &failed;
    const int code = setjmp(failed);
    if (!code) {
        look_check(task->base, p, c, task->target, task->check, look_state.result);
        native_finish(p, c);
        checkout_packet_headers(task);
        finish_worker_owners(p, c);
    } else {
        close(native_signals[1]);
        close(owned_fd[1]);
    }
    checkout_failure = NULL;
    task->result = code;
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

static bool checkout_start(int64_t base, GRef p, GRef c, int64_t fn, LeaseCheck check) {
    uint64_t before = delta_ns();
    checkout = (Checkout){.base = base, .target = fn, .check = check};
    if (!checkout_snapshot(&checkout, p, c)) {
        checkout_dispose(&checkout);
        fputs("LIVE_CHECKOUT_SHAPE_REJECT\n", stderr);
        return false;
    }
    if (pthread_create(&checkout.thread, NULL, checkout_run, &checkout) != 0) {
        checkout_dispose(&checkout);
        return false;
    }
    checkout.started = true;
    fprintf(stderr, "LIVE_CHECKOUT_START %zu %zu %" PRIu64 "\n",
            checkout.extent_count, checkout.bytes, delta_ns() - before);
    return true;
}

static int checkout_join(void) {
    if (!checkout.started) return 0;
    SPARSE_REQUIRE(pthread_join(checkout.thread, NULL) == 0);
    int status = checkout.result;
    checkout_dispose(&checkout);
    fprintf(stderr, "LIVE_CHECKOUT_JOIN %d\n", status);
    return status;
}
