// Snapshot 97 diagnostic builds only. Counters follow the calling compiler thread.
#include <linux/perf_event.h>
#include <sys/syscall.h>
#include <sys/resource.h>
static int lp_fd[4];
static uint64_t lp_read(int index) {
    uint64_t n;
    if (read(lp_fd[index], &n, sizeof n) != sizeof n)
        abort();
    return n;
}
static uint64_t lp_ns(clockid_t id) {
    struct timespec t;
    clock_gettime(id, &t);
    return t.tv_sec * 1000000000ULL + t.tv_nsec;
}
static int lp_stage;
static struct lp_mark {
    int stage;
    uint64_t thread, time, counts[4];
} lp_marks[256];
static int lp_n;
static __attribute__((noinline)) void lp_mark(int stage) {
    if (lp_n >= 256)
        abort();
    struct lp_mark *m = &lp_marks[lp_n++];
    m->stage = stage;
    m->thread = lp_ns(CLOCK_THREAD_CPUTIME_ID);
    m->time = lp_ns(CLOCK_MONOTONIC);
    for (int i = 0; i < 4; i++)
        m->counts[i] = lp_read(i);
    lp_stage = stage;
}
static __attribute__((noinline)) void lp_start(void) {
    const int codes[] = {PERF_COUNT_HW_INSTRUCTIONS, PERF_COUNT_HW_CPU_CYCLES,
                         PERF_COUNT_HW_BRANCH_MISSES, PERF_COUNT_HW_CACHE_MISSES};
    lp_n = 0;
    for (int i = 0; i < 4; i++) {
        struct perf_event_attr a = {.type = PERF_TYPE_HARDWARE,
                                    .size = sizeof a,
                                    .config = codes[i],
                                    .exclude_kernel = 1,
                                    .exclude_hv = 1,
                                    .pinned = 1};
        lp_fd[i] = syscall(SYS_perf_event_open, &a, 0, -1, -1, 0);
        if (lp_fd[i] < 0) {
            perror("perf_event_open");
            abort();
        }
    }
    lp_mark(1);
}
#ifdef VISITS
struct lp_hit {
    int stage, fn, frame, node, kind;
};
static struct lp_hit lp_hits[1 << 23];
static int lp_count;
static __attribute__((noinline)) void lp_hit(int fn, int frame, int node, int kind) {
    if (lp_count >= 1 << 23)
        abort();
    lp_hits[lp_count++] = (struct lp_hit){lp_stage, fn, frame, node, kind};
}
static uint64_t lp_nested;
struct lp_frame {
    int stage, fn, frame;
    uint64_t own;
};
static struct lp_frame lp_frames[1 << 19];
static int lp_used;
static __attribute__((noinline)) void lp_exit(int fn, int frame, uint64_t start, uint64_t nested) {
    uint64_t delta = lp_read(0) - start;
    if (lp_used >= 1 << 19)
        abort();
    lp_frames[lp_used++] = (struct lp_frame){lp_stage, fn, frame, delta - (lp_nested - nested)};
    lp_nested = nested + delta;
}
#endif
static __attribute__((noinline)) void lp_end(void) {
    lp_mark(0);
    for (int i = 0; i < 4; i++)
        close(lp_fd[i]);
    for (int i = 0; i < lp_n - 1; i++) {
        struct lp_mark *m = &lp_marks[i], *end = m + 1;
        fprintf(stderr, "%d %lu %lu", m->stage, end->thread - m->thread, end->time - m->time);
        for (int j = 0; j < 4; j++)
            fprintf(stderr, " %lu", end->counts[j] - m->counts[j]);
        fputc('\n', stderr);
    }
#ifdef VISITS
    FILE *f = fopen("hits.bin", "wb");
    if (!f || fwrite(lp_hits, sizeof *lp_hits, lp_count, f) != lp_count || fclose(f))
        abort();
    f = fopen("frames.bin", "wb");
    if (!f || fwrite(lp_frames, sizeof *lp_frames, lp_used, f) != lp_used || fclose(f))
        abort();
#endif
}
