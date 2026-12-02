#include <sys/resource.h>

typedef struct {
    uint64_t wall;
    struct rusage thread;
    struct rusage process;
} PostSample;

static int post_profile;

static uint64_t post_time(struct timeval time) {
    return (uint64_t)time.tv_sec * 1000000000 + (uint64_t)time.tv_usec * 1000;
}

static PostSample post_sample(void) {
    PostSample sample = {0};
    if (post_profile) {
        struct timespec time;
        clock_gettime(CLOCK_MONOTONIC, &time);
        sample.wall = (uint64_t)time.tv_sec * 1000000000 + (uint64_t)time.tv_nsec;
        getrusage(RUSAGE_THREAD, &sample.thread);
        getrusage(RUSAGE_SELF, &sample.process);
    }
    return sample;
}

static void post_phase(const char *phase, PostSample start) {
    if (!post_profile) return;
    PostSample end = post_sample();
    fprintf(stderr, "LIVE_POST_PHASE %s %" PRIu64 " %" PRIu64 " %" PRIu64
            " %ld %ld %" PRIu64 " %" PRIu64 " %ld %ld\n", phase, end.wall - start.wall,
            post_time(end.thread.ru_utime) - post_time(start.thread.ru_utime),
            post_time(end.thread.ru_stime) - post_time(start.thread.ru_stime),
            end.thread.ru_minflt - start.thread.ru_minflt, end.thread.ru_nivcsw - start.thread.ru_nivcsw,
            post_time(end.process.ru_utime) - post_time(start.process.ru_utime),
            post_time(end.process.ru_stime) - post_time(start.process.ru_stime),
            end.process.ru_minflt - start.process.ru_minflt, end.process.ru_nivcsw - start.process.ru_nivcsw);
}

typedef struct {
    const char *name;
    const GArray *array;
    size_t bytes;
    uint64_t resident_kib;
    uint64_t huge_kib;
} PostInput;

static void post_layout(PostInput *inputs, size_t count) {
    FILE *f = fopen("/proc/self/smaps", "r");
    if (!f) return;
    char line[256];
    uintptr_t lo = 0, hi = 0;
    while (fgets(line, sizeof line, f)) {
        uintptr_t next_lo, next_hi;
        if (sscanf(line, "%" SCNxPTR "-%" SCNxPTR, &next_lo, &next_hi) == 2) {
            lo = next_lo;
            hi = next_hi;
            continue;
        }
        uint64_t size;
        int rss = sscanf(line, "Rss: %" SCNu64 " kB", &size) == 1;
        if (!rss && sscanf(line, "AnonHugePages: %" SCNu64 " kB", &size) != 1) continue;
        for (size_t i = 0; i < count; ++i) {
            PostInput *input = &inputs[i];
            uintptr_t begin = (uintptr_t)input->array->data;
            if (!input->bytes || lo >= begin + input->bytes || hi <= begin) continue;
            if (rss) input->resident_kib += size;
            else input->huge_kib += size;
        }
    }
    fclose(f);
    for (size_t i = 0; i < count; ++i) {
        const PostInput *input = &inputs[i];
        fprintf(stderr, "LIVE_POST_LAYOUT %s %zu %" PRIu64 " %" PRIu64 "\n",
                input->name, input->bytes, input->resident_kib, input->huge_kib);
    }
}

static void post_inputs(PostInput *inputs, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        const PostInput *input = &inputs[i];
        uint64_t fingerprint = UINT64_C(14695981039346656037);
        for (size_t byte = 0; byte < input->bytes; ++byte) {
            fingerprint ^= input->array->data[byte];
            fingerprint *= UINT64_C(1099511628211);
        }
        fprintf(stderr, "LIVE_POST_INPUT %s %" PRId64 " %016" PRIx64 "\n",
                input->name, input->array->len, fingerprint);
    }
}

static void post_promote(const PostInput *input) {
    const uintptr_t huge = 2u << 20;
    uintptr_t begin = (uintptr_t)input->array->data;
    uintptr_t first = (begin + huge - 1) & ~(huge - 1);
    uintptr_t end = (begin + input->bytes) & ~(huge - 1);
    if (end <= first) return;
    size_t accepted = 0;
    for (uintptr_t at = first; at < end; at += huge)
        if (madvise((void *)at, huge, MADV_COLLAPSE) == 0) ++accepted;
    fprintf(stderr, "LIVE_POST_PROMOTE %s %zu %zu\n", input->name, accepted,
            (size_t)((end - first) / huge));
}

static void post_scratch(int64_t base, const char *point) {
    int measure = getenv("GOOSE_POSTCHECK_SCRATCH_LAYOUT") != NULL;
    int reset = strcmp(point, "enter") == 0 && getenv("GOOSE_POSTCHECK_SCRATCH_RESET");
    if (!measure && !reset) return;
    const struct { const char *name; int slot; } slots[] = {
        {"cells", 4}, {"frames", 5}, {"held_walks", 6}, {"failures", 16},
    };
    PostSample start = post_sample();
    size_t page = (size_t)sysconf(_SC_PAGESIZE);
    for (size_t i = 0; i < sizeof slots / sizeof *slots; ++i) {
        GRegion *region = g_region_slot(base + slots[i].slot);
        size_t used = region->base ? (size_t)(region->stack.top - region->base) : 0;
        size_t bytes = (region->high_water + page - 1) & ~(page - 1);
        int cleared = 0;
        // The lifetime activation may reuse a slot whose previous contents are gone.
        // Only discard pages when the old watermark has no live allocation.
        if (reset && region->base && !used && !region->capacity && bytes >= 2u * 1024 * 1024 &&
            bytes <= region->usable && (uintptr_t)region->base % page == 0) {
            cleared = madvise(region->base, bytes, MADV_DONTNEED) == 0;
            if (cleared) (void)madvise(region->base, bytes, MADV_HUGEPAGE);
        }
        fprintf(stderr, "LIVE_POST_SCRATCH %s %s %" PRIxPTR " %zu %zu %d\n",
                point, slots[i].name, (uintptr_t)region->base, used, bytes, cleared);
    }
    if (reset) post_phase("reset_scratch", start);
}

static void post_check_handoff(GRef program, const GArray *parents, const GArray *depths,
                               const GArray *functions, const GArray *pools) {
    post_profile = getenv("GOOSE_POSTCHECK_PROFILE") != NULL;
    int digest = getenv("GOOSE_POSTCHECK_DIGEST") != NULL;
    int layout = getenv("GOOSE_POSTCHECK_LAYOUT") != NULL;
    const char *promote = getenv("GOOSE_POSTCHECK_PROMOTE");
    if (!digest && !layout && !promote) return;
    const g_t29 *p = (const g_t29 *)g_ptr(program);
    PostInput inputs[] = {
        {"nodes", (const GArray *)g_ptr(p->f4)}, {"types", (const GArray *)g_ptr(p->f5)},
        {"symbols", (const GArray *)g_ptr(p->f11)}, {"node_extra_slots", (const GArray *)g_ptr(p->f6)},
        {"node_extra_direct", (const GArray *)g_ptr(p->f7)}, {"node_extras", (const GArray *)g_ptr(p->f8)},
        {"type_properties", (const GArray *)g_ptr(p->f14)}, {"type_holds", (const GArray *)g_ptr(p->f21)},
        {"scope_parent", parents}, {"scope_depth", depths},
        {"scope_functions", functions}, {"pool_references", pools},
    };
    size_t count = sizeof inputs / sizeof *inputs;
    for (size_t i = 0; i < count; ++i) {
        const GArray *array = inputs[i].array;
        if (array->len) inputs[i].bytes = (size_t)array->len * (size_t)array->region->width;
    }
    if (promote) {
        PostSample start = post_sample();
        int primary = strcmp(promote, "inputs") == 0;
        if (!primary && strcmp(promote, "extras") != 0) abort();
        for (size_t i = 0; i < count; ++i) {
            const char *name = inputs[i].name;
            if (strcmp(name, "node_extra_direct") == 0 ||
                (primary && (strcmp(name, "nodes") == 0 || strcmp(name, "symbols") == 0 ||
                             strcmp(name, "types") == 0)))
                post_promote(&inputs[i]);
        }
        post_phase("promote", start);
    }
    if (layout) post_layout(inputs, count);
    if (digest) post_inputs(inputs, count);
}
