/* Linux-only measurement of publishing an ordinary ordered checker closure. */
#include <sys/wait.h>
#include <sys/mman.h>
#include <time.h>
#include <fcntl.h>

#define DELTA_COUNT(a) (sizeof(a) / sizeof(*(a)))
enum { DELTA_TABLES = DELTA_COUNT(delta_model) + DELTA_COUNT(delta_checker),
       DELTA_LIMIT = 16 * 1024 * 1024, DELTA_DEPTH = 512, DELTA_MAX_TARGETS = 32 };

typedef struct { uint64_t offset, size; } DeltaRange;
typedef struct {
    int64_t count, width, capacity, base_offset, top_offset, entry_offset;
    uint64_t high_water, ranges;
    int mapped;
} DeltaTable;
typedef struct {
    int valid;
    uint64_t size, data_bytes, ranges, live_bytes, sampled_bytes, appended_bytes;
    uint64_t clear_ns, check_ns, pack_ns;
} DeltaHeader;
typedef struct {
    GRef reference;
    GArray array;
    DeltaTable table;
} DeltaBefore;

static DeltaHeader *delta_shared;
static DeltaBefore delta_before[DELTA_TABLES];
static uint64_t delta_trace_start[DELTA_DEPTH], delta_trace_children[DELTA_DEPTH];
static int delta_trace_depth;
static size_t delta_write_at, delta_read_at, delta_page;
static int delta_pagemap = -1, delta_clear = -1, delta_child, delta_ready, delta_trace;
static int delta_count, delta_parent_mem = -1, delta_compare_pages;
static int64_t delta_targets[DELTA_MAX_TARGETS];

static uint64_t delta_ns(void) {
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) abort();
    return (uint64_t)now.tv_sec * 1000000000 + (uint64_t)now.tv_nsec;
}

static GRef delta_ref(const void *p, const void *c, size_t i) {
    GRef ref;
    if (i < DELTA_COUNT(delta_model))
        memcpy(&ref, (const unsigned char *)p + delta_model[i], sizeof ref);
    else
        memcpy(&ref, (const unsigned char *)c + delta_checker[i - DELTA_COUNT(delta_model)], sizeof ref);
    return ref;
}

static DeltaTable delta_table(GArray array) {
    GRegion *r = array.region;
    int mapped = r->base != NULL;
    return (DeltaTable){
        .count = array.len, .width = r->width, .capacity = r->capacity,
        .base_offset = mapped && array.data != &g_empty_byte ? array.data - r->base : -1,
        .top_offset = mapped && r->stack.top ? r->stack.top - r->base : -1,
        .entry_offset = mapped && r->entry ? r->entry - r->base : -1,
        .high_water = r->high_water, .mapped = mapped,
    };
}

static int delta_capture(void *p, void *c) {
    for (size_t i = 0; i < DELTA_TABLES; i++) {
        GRef ref = delta_ref(p, c, i);
        GArray array;
        memcpy(&array, g_address(ref), sizeof array);
        if (!array.region || array.region->freelist || array.region->free_count || array.region->free_mode)
            return 0;
        for (size_t prev = 0; prev < i; prev++)
            if (delta_before[prev].array.region == array.region) return 0;
        delta_before[i] = (DeltaBefore){ref, array, delta_table(array)};
    }
    return 1;
}

static void delta_append(const void *source, size_t size) {
    if (size > DELTA_LIMIT - delta_write_at) _exit(3);
    memcpy((unsigned char *)delta_shared + delta_write_at, source, size);
    delta_write_at += size;
}

static const unsigned char *delta_read(size_t size) {
    if (delta_read_at > delta_shared->size || size > delta_shared->size - delta_read_at)
        return NULL;
    const unsigned char *ptr = (const unsigned char *)delta_shared + delta_read_at;
    delta_read_at += size;
    return ptr;
}

static void delta_write_range(DeltaTable *table, const unsigned char *data, uint64_t offset, uint64_t size) {
    if (!size) return;
    DeltaRange range = {offset, size};
    delta_append(&range, sizeof range);
    delta_append(data + offset, size);
    table->ranges++;
    delta_shared->data_bytes += size;
    delta_shared->ranges++;
}

static int delta_pread(int fd, void *out, size_t bytes, off_t offset) {
    unsigned char *at = out;
    while (bytes != 0) {
        ssize_t got = pread(fd, at, bytes, offset);
        if (got < 0 && errno == EINTR) continue;
        if (got <= 0) return 0;
        offset += got;
        at += got;
        bytes -= (size_t)got;
    }
    return 1;
}

/* This audit reads the paused parent's unchanged copy through an inherited
 * read-only descriptor. Keep the comparison within pages already reported
 * dirty, and always send newly live bytes. */
static void delta_diff_range(DeltaTable *table, const unsigned char *data, size_t offset,
                             size_t size, size_t old_bytes) {
    const size_t grain = 64;
    size_t end = offset + size;
    size_t compare_end = end < old_bytes ? end : old_bytes;
    delta_shared->sampled_bytes += size;
    if (delta_parent_mem < 0 || offset >= compare_end) {
        delta_write_range(table, data, offset, size);
        return;
    }
    unsigned char original[65536];
    size_t changed = SIZE_MAX;
    while (offset < compare_end) {
        size_t bytes = compare_end - offset;
        if (bytes > sizeof original) bytes = sizeof original;
        if (!delta_pread(delta_parent_mem, original, bytes, (off_t)(uintptr_t)(data + offset)))
            _exit(7);
        for (size_t at = 0; at < bytes;) {
            size_t n = bytes - at < grain ? bytes - at : grain;
            if (memcmp(data + offset + at, original + at, n) != 0) {
                if (changed == SIZE_MAX) changed = offset + at;
            } else if (changed != SIZE_MAX) {
                delta_write_range(table, data, changed, offset + at - changed);
                changed = SIZE_MAX;
            }
            at += n;
        }
        offset += bytes;
    }
    if (changed != SIZE_MAX) delta_write_range(table, data, changed, end - changed);
    else delta_write_range(table, data, compare_end, end - compare_end);
}

static void delta_write_dirty(const unsigned char *data, size_t old_bytes, size_t new_bytes, DeltaTable *table) {
    size_t base = (uintptr_t)data / delta_page;
    size_t tail = (uintptr_t)data % delta_page;
    size_t pages = (tail + old_bytes + delta_page - 1) / delta_page;
    size_t start = SIZE_MAX, end = 0;
    delta_shared->appended_bytes += new_bytes - old_bytes;
    uint64_t slots[2048];
    for (size_t i = 0; i < pages;) {
        size_t count = pages - i;
        if (count > DELTA_COUNT(slots)) count = DELTA_COUNT(slots);
        if (!delta_pread(delta_pagemap, slots, count * sizeof *slots, (off_t)((base + i) * sizeof *slots)))
            _exit(4);
        for (size_t slot = 0; slot < count; slot++) {
            if ((slots[slot] & (UINT64_C(1) << 55)) != 0) {
                size_t first = i + slot == 0 ? 0 : (i + slot) * delta_page - tail;
                size_t last = (i + slot + 1) * delta_page - tail;
                if (last > old_bytes) last = old_bytes;
                if (start == SIZE_MAX) start = first;
                else if (end != first) {
                    delta_diff_range(table, data, start, end - start, old_bytes);
                    start = first;
                }
                end = last;
            }
        }
        i += count;
    }
    if (start != SIZE_MAX) {
        if (end == old_bytes) {
            delta_diff_range(table, data, start, new_bytes - start, old_bytes);
            return;
        }
        delta_diff_range(table, data, start, end - start, old_bytes);
    }
    delta_diff_range(table, data, old_bytes, new_bytes - old_bytes, old_bytes);
}

static void delta_pack(void *p, void *c) {
    delta_write_at = sizeof *delta_shared;
    delta_append(p, sizeof(DeltaProgram));
    delta_append(c, sizeof(DeltaChecker));
    for (size_t i = 0; i < DELTA_TABLES; i++) {
        GArray current;
        DeltaBefore *old = &delta_before[i];
        if (delta_ref(p, c, i) != old->reference) _exit(5);
        memcpy(&current, g_address(old->reference), sizeof current);
        if (current.region != old->array.region || current.region->freelist ||
            current.region->free_count || current.region->free_mode) _exit(5);
        DeltaTable table = delta_table(current);
        size_t at = delta_write_at;
        delta_append(&table, sizeof table);
        if (current.len > 0) {
            if (table.width <= 0 || table.base_offset < 0 || !table.mapped) _exit(5);
            size_t bytes = (size_t)current.len * (size_t)table.width;
            delta_shared->live_bytes += bytes;
            if (old->array.len > 0 && old->array.data == current.data && old->table.width == table.width) {
                size_t prior = (size_t)old->array.len * (size_t)table.width;
                delta_write_dirty(current.data, prior < bytes ? prior : bytes, bytes, &table);
            } else {
                delta_shared->appended_bytes += bytes;
                delta_diff_range(&table, current.data, 0, bytes, 0);
            }
        }
        memcpy((unsigned char *)delta_shared + at, &table, sizeof table);
    }
    delta_shared->size = delta_write_at;
}

static int delta_apply(void *p, void *c, int apply) {
    delta_read_at = sizeof *delta_shared;
    const void *p_image = delta_read(sizeof(DeltaProgram));
    const void *c_image = delta_read(sizeof(DeltaChecker));
    if (!p_image || !c_image) return 0;
    for (size_t i = 0; i < DELTA_TABLES; i++) {
        DeltaBefore *old = &delta_before[i];
        if (delta_ref(p_image, c_image, i) != old->reference) return 0;
        DeltaTable table;
        const void *meta = delta_read(sizeof table);
        if (!meta) return 0;
        memcpy(&table, meta, sizeof table);
        if (table.count < 0 || table.capacity < 0 || table.width < 0 ||
            table.base_offset < -1 || table.top_offset < -1 || table.entry_offset < -1 ||
            (table.count > 0 && (table.width == 0 || table.base_offset < 0)) ||
            (table.width != 0 && (uint64_t)table.count > INT64_MAX / (uint64_t)table.width))
            return 0;
        if (!table.mapped && (table.base_offset != -1 || table.top_offset != -1 ||
                              table.entry_offset != -1 || old->table.mapped)) return 0;
        size_t bytes = (size_t)table.count * (size_t)table.width;
        GRegion *region = old->array.region;
        if (apply && table.mapped && !region->base) g_region_map(region);
        if (region->base && (table.base_offset > (int64_t)region->usable ||
            table.top_offset > (int64_t)region->usable || table.entry_offset > (int64_t)region->usable ||
            (table.base_offset >= 0 && bytes > region->usable - (size_t)table.base_offset))) {
            if (apply) abort();
            return 0;
        }
        unsigned char *data = &g_empty_byte;
        if (apply && table.base_offset >= 0) data = region->base + table.base_offset;
        uint64_t previous = 0;
        for (uint64_t n = 0; n < table.ranges; n++) {
            DeltaRange range;
            const void *image = delta_read(sizeof range);
            if (!image) return 0;
            memcpy(&range, image, sizeof range);
            if (range.offset < previous || range.offset > bytes || range.size > bytes - range.offset)
                return 0;
            image = delta_read((size_t)range.size);
            if (!image) return 0;
            if (apply) memcpy(data + range.offset, image, (size_t)range.size);
            previous = range.offset + range.size;
        }
        if (apply) {
            GArray array = {data, table.count, region};
            region->width = table.width;
            region->capacity = table.capacity;
            region->stack.top = table.top_offset < 0 ? NULL : region->base + table.top_offset;
            region->entry = table.entry_offset < 0 ? NULL : region->base + table.entry_offset;
            region->high_water = table.high_water;
            memcpy(g_address(old->reference), &array, sizeof array);
            g_header_changed(old->reference);
        }
    }
    if (delta_read_at != delta_shared->size) return 0;
    if (apply) {
        memcpy(p, p_image, sizeof(DeltaProgram));
        memcpy(c, c_image, sizeof(DeltaChecker));
    }
    return 1;
}

static void delta_init(void) {
    const char *setting = getenv("GOOSE_DELTA_CALLS");
    if (!setting) return;
    if (strcmp(setting, "trace") == 0) {
        delta_trace = 1;
        return;
    }
    delta_compare_pages = getenv("GOOSE_DELTA_COMPARE_PAGES") != NULL;
    while (*setting && delta_count < DELTA_MAX_TARGETS) {
        char *end = NULL;
        int64_t id = (int64_t)strtoll(setting, &end, 10);
        if (end == setting || id < 0 || (*end && *end != ',')) {
            delta_count = 0;
            return;
        }
        delta_targets[delta_count++] = id;
        setting = *end ? end + 1 : end;
    }
    long page = sysconf(_SC_PAGESIZE);
    if (page <= 0) { delta_count = 0; return; }
    delta_page = (size_t)page;
}

static int64_t delta_begin_native(void *p, void *c, int64_t node, int64_t target) {
    if (delta_child) return 0;
    if (!delta_ready) {
        delta_init();
        delta_ready = 1;
    }
    if (delta_trace) {
        int i = delta_trace_depth++;
        if (i >= DELTA_DEPTH) abort();
        delta_trace_children[i] = 0;
        delta_trace_start[i] = delta_ns();
        return 1;
    }
    size_t selected = 0;
    while (selected < (size_t)delta_count && delta_targets[selected] != node) selected++;
    if (selected == (size_t)delta_count) return 0;
    delta_targets[selected] = -1;
    uint64_t start = delta_ns();
    if (!delta_capture(p, c)) {
        fprintf(stderr, "DELTA_UNSUPPORTED %" PRId64 " %" PRId64 "\n", node, target);
        return 0;
    }
    if (!delta_shared) {
        g_cpool_shutdown();
        void *mapping = mmap(NULL, DELTA_LIMIT, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        if (mapping == MAP_FAILED) return 0;
        delta_shared = mapping;
    }
    if (delta_compare_pages && delta_parent_mem < 0) {
        delta_parent_mem = open("/proc/self/mem", O_RDONLY | O_CLOEXEC);
        if (delta_parent_mem < 0) {
            fprintf(stderr, "DELTA_UNSUPPORTED %" PRId64 " %" PRId64 "\n", node, target);
            return 0;
        }
    }
    *delta_shared = (DeltaHeader){0};
    pid_t pid = fork();
    if (pid < 0) return 0;
    if (pid == 0) {
        delta_child = 1;
        uint64_t began = delta_ns();
        delta_clear = open("/proc/self/clear_refs", O_WRONLY | O_CLOEXEC);
        delta_pagemap = open("/proc/self/pagemap", O_RDONLY | O_CLOEXEC);
        if (delta_clear < 0 || delta_pagemap < 0 || write(delta_clear, "4\n", 2) != 2) _exit(6);
        delta_shared->clear_ns = delta_ns() - began;
        delta_trace_start[0] = delta_ns();
        return 2;
    }

    int status;
    pid_t got;
    do { got = waitpid(pid, &status, 0); } while (got < 0 && errno == EINTR);
    if (got < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0 || !delta_shared->valid ||
        delta_shared->size > DELTA_LIMIT || !delta_apply(p, c, 0)) {
        fprintf(stderr, "DELTA_FALLBACK %" PRId64 " %" PRId64 " %d\n", node, target, got < 0 ? -1 : status);
        return 0;
    }
    uint64_t validate_end = delta_ns();
    if (!delta_apply(p, c, 1)) abort();
    uint64_t finish = delta_ns();
    fprintf(stderr, "DELTA_APPLIED %" PRId64 " %" PRId64 " %" PRIu64 " %" PRIu64 " %" PRIu64
            " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64
            " %" PRIu64 " %" PRIu64 "\n",
            node, target, finish - start, delta_shared->clear_ns, delta_shared->check_ns,
            delta_shared->pack_ns, finish - validate_end, delta_shared->size,
            delta_shared->data_bytes, delta_shared->ranges, delta_shared->live_bytes,
            delta_shared->sampled_bytes, delta_shared->appended_bytes);
    return -1;
}

static void delta_end_native(void *p, void *c, int64_t mode, int64_t node, int64_t target) {
    uint64_t now = delta_ns();
    if (mode == 1) {
        int i = --delta_trace_depth;
        uint64_t ns = now - delta_trace_start[i];
        if (i > 0) delta_trace_children[i - 1] += ns;
        if (ns >= 300000)
            fprintf(stderr, "DELTA_TRACE %" PRId64 " %" PRId64 " %d %" PRIu64 " %" PRIu64 "\n",
                    node, target, i, ns, delta_trace_children[i]);
        return;
    }
    delta_shared->check_ns = now - delta_trace_start[0];
    delta_pack(p, c);
    delta_shared->pack_ns = delta_ns() - now;
    delta_shared->valid = 1;
    _exit(0);
}
