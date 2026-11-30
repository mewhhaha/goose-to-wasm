#include <sys/resource.h>

typedef struct {
    int64_t launch, demand;
    uint64_t begin;
    struct rusage baseline;
    bool initialized;
} DemandSpan;
static DemandSpan demand_span;

static int64_t micros(struct timeval time) {
    return time.tv_sec * INT64_C(1000000) + time.tv_usec;
}

static void mark_demand_span(int64_t node) {
    if (!demand_span.initialized) {
        demand_span.initialized = true;
        const char *s = getenv("GOOSE_NATIVE_MEASURE_SPAN");
        if (s) SPARSE_REQUIRE(sscanf(s, "%" SCNd64 ":%" SCNd64,
                                   &demand_span.launch, &demand_span.demand) == 2);
        else demand_span.launch = demand_span.demand = -1;
    }
    if (node == demand_span.launch) {
        SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &demand_span.baseline) == 0);
        demand_span.begin = delta_ns();
    } else if (node == demand_span.demand && demand_span.begin) {
        uint64_t elapsed = delta_ns() - demand_span.begin;
        struct rusage now;
        SPARSE_REQUIRE(getrusage(RUSAGE_SELF, &now) == 0);
        const struct rusage *first = &demand_span.baseline;
        fprintf(stderr, "NATIVE_DEMAND_SPAN %" PRIu64 " %ld %ld %" PRId64 " %" PRId64 " %ld %ld\n",
                elapsed, now.ru_minflt - first->ru_minflt, now.ru_majflt - first->ru_majflt,
                micros(now.ru_utime) - micros(first->ru_utime), micros(now.ru_stime) - micros(first->ru_stime),
                now.ru_nvcsw - first->ru_nvcsw, now.ru_nivcsw - first->ru_nivcsw);
        demand_span.begin = 0;
    }
}
