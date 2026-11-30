#include <sys/resource.h>

typedef struct {
    uint64_t elapsed, user, system;
    long minor;
} CheckpointSpan;

static bool checkpoint_span_enabled, checkpoint_span_serial;
static CheckpointSpan checkpoint_launch, checkpoint_demand;

static uint64_t checkpoint_timeval(struct timeval v) {
    return (uint64_t)v.tv_sec * UINT64_C(1000000000) + (uint64_t)v.tv_usec * 1000;
}

static void checkpoint_span_read(CheckpointSpan *out) {
    struct rusage use;
    uint64_t at = delta_ns();
    SPARSE_REQUIRE(getrusage(RUSAGE_THREAD, &use) == 0);
    *out = (CheckpointSpan){
        at, checkpoint_timeval(use.ru_utime), checkpoint_timeval(use.ru_stime), use.ru_minflt,
    };
}

static void checkpoint_span_line(const char *name, CheckpointSpan a, CheckpointSpan b) {
    fprintf(stderr, "LIVE_CHECKPOINT_SPAN %s %" PRIu64 " %" PRIu64 " %" PRIu64 " %ld\n",
            name, b.elapsed - a.elapsed, b.user - a.user, b.system - a.system, b.minor - a.minor);
}

static void checkpoint_span_report(void) {
    CheckpointSpan end;
    checkpoint_span_read(&end);
    checkpoint_span_line("prefix", checkpoint_launch, checkpoint_demand);
    checkpoint_span_line("join", checkpoint_demand, end);
}
