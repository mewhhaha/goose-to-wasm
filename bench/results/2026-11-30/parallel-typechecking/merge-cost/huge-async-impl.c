#include <poll.h>
#include <sys/syscall.h>

static const size_t huge_bytes = 2u << 20;
static const int huge_tables[] = {T_P_nodes, T_P_types, T_P_symbols};
enum { HUGE_TABLE_COUNT = sizeof huge_tables / sizeof *huge_tables };

typedef struct { uintptr_t first, end; } HugeExtent;
static HugeExtent inherited_huge[HUGE_TABLE_COUNT];
static int huge_wait_fd = -1;
static bool huge_restore_started;
static pthread_t huge_restore_thread;

static HugeExtent huge_extent(GRef p, GRef c, int table) {
    GArray a = sparse_array((DeltaProgram *)g_address(p), (DeltaChecker *)g_address(c), table);
    if (!a.len || a.data != a.region->base || a.data != a.region->entry) return (HugeExtent){0};
    uintptr_t base = (uintptr_t)a.data;
    // The runtime excludes the first 2 MiB from transparent huge pages.
    return (HugeExtent){
        (base + 2 * huge_bytes - 1) & ~(uintptr_t)(huge_bytes - 1),
        (base + (size_t)a.len * (size_t)a.region->width) & ~(uintptr_t)(huge_bytes - 1),
    };
}

static void collapse_extents(const char *phase, const HugeExtent *extents) {
    uint64_t start = delta_ns();
    size_t success = 0, rejected = 0;
    for (size_t n = 0; n < HUGE_TABLE_COUNT; ++n) {
        for (uintptr_t at = extents[n].first; at < extents[n].end; at += huge_bytes) {
            if (madvise((void *)at, huge_bytes, MADV_COLLAPSE) == 0) ++success;
            else ++rejected;
        }
    }
    fprintf(stderr, "LIVE_HUGE_RESTORE %s %zu %zu %" PRIu64 "\n",
            phase, success, rejected, delta_ns() - start);
}

static void *restore_after_worker(void *arg) {
    (void)arg;
    struct pollfd ready = {huge_wait_fd, POLLIN, 0};
    int status;
    do { status = poll(&ready, 1, -1); } while (status < 0 && errno == EINTR);
    SPARSE_REQUIRE(status == 1 && (ready.revents & (POLLIN | POLLHUP)));
    SPARSE_REQUIRE(close(huge_wait_fd) == 0);
    collapse_extents("inherited", inherited_huge);
    return NULL;
}

static void join_huge_restore(void) {
    if (!huge_restore_started) return;
    uint64_t start = delta_ns();
    SPARSE_REQUIRE(pthread_join(huge_restore_thread, NULL) == 0);
    huge_restore_started = false;
    fprintf(stderr, "LIVE_HUGE_RESTORE_JOIN %" PRIu64 "\n", delta_ns() - start);
}

static void begin_huge_restore(GRef p, GRef c) {
    const char *request = getenv("GOOSE_NATIVE_LIFETIME_HUGE");
    if (!request || strcmp(request, "async")) return;
    huge_wait_fd = (int)syscall(SYS_pidfd_open, look_state.pid, 0);
    if (huge_wait_fd < 0) return;
    for (size_t i = 0; i < HUGE_TABLE_COUNT; ++i)
        inherited_huge[i] = huge_extent(p, c, huge_tables[i]);
    huge_restore_started = pthread_create(&huge_restore_thread, NULL, restore_after_worker, NULL) == 0;
    if (huge_restore_started) SPARSE_REQUIRE(atexit(join_huge_restore) == 0);
    else SPARSE_REQUIRE(close(huge_wait_fd) == 0);
}

static void restore_dense_pages(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_LIFETIME_HUGE")) return;
    bool inherited = huge_restore_started;
    join_huge_restore();
    HugeExtent remaining[HUGE_TABLE_COUNT];
    for (size_t i = 0; i < HUGE_TABLE_COUNT; ++i) {
        remaining[i] = huge_extent(p, c, huge_tables[i]);
        if (inherited && inherited_huge[i].end > remaining[i].first)
            remaining[i].first = inherited_huge[i].end;
    }
    collapse_extents(inherited ? "tail" : "all", remaining);
}
