/* Frozen Blot2 fork experiment. Each span covers complete pages of one
 * live, region-owned table. Leave partial pages and append space alone. */
#include <sys/resource.h>
#include <ucontext.h>

typedef struct {
    uintptr_t base;
    size_t pages;
    volatile sig_atomic_t *access;
    int64_t rows, width;
} SnapshotTable;

typedef struct {
    unsigned table;
    size_t first, end;
} SnapshotRange;

static SnapshotTable snapshot_tables[DELTA_TABLES];
static SnapshotRange snapshot_ranges[1024];
static size_t snapshot_page, snapshot_range_count, snapshot_restorable;
static bool snapshot_active, snapshot_tracking, snapshot_guard;
static uint64_t snapshot_start;
static struct rusage snapshot_before;
static struct sigaction snapshot_previous;
static int snapshot_pipe[2] = {-1, -1};

static uint64_t snapshot_us(struct timeval value) {
    return (uint64_t)value.tv_sec * 1000000 + (uint64_t)value.tv_usec;
}

static void snapshot_mark(void) {
    if (!getenv("GOOSE_LOWER_COW_WINDOW")) return;
    if (getrusage(RUSAGE_SELF, &snapshot_before) == 0) snapshot_start = delta_ns();
}

static void snapshot_demand(void) {
    if (snapshot_pipe[1] >= 0) {
        close(snapshot_pipe[1]);
        snapshot_pipe[1] = -1;
    }
    if (!snapshot_start) return;
    const uint64_t elapsed = delta_ns() - snapshot_start;
    struct rusage now;
    if (getrusage(RUSAGE_SELF, &now) == 0)
        fprintf(stderr, "LOWER_COW_WINDOW %" PRIu64 " %" PRIu64 " %" PRIu64 " %ld\n",
                elapsed, snapshot_us(now.ru_utime) - snapshot_us(snapshot_before.ru_utime),
                snapshot_us(now.ru_stime) - snapshot_us(snapshot_before.ru_stime),
                now.ru_minflt - snapshot_before.ru_minflt);
    snapshot_start = 0;
}

static void snapshot_layout(GRef p, GRef c, bool track) {
    const long page = sysconf(_SC_PAGESIZE);
    SPARSE_REQUIRE(page >= 4096 && ((page - 1) & page) == 0);
    snapshot_page = (size_t)page;
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        const GArray a = first_sparse_array((const DeltaProgram *)g_address(p),
                                            (const DeltaChecker *)g_address(c), i);
        const GRegion *region = a.region;
        if (!region || !a.data || a.data != region->base || a.data != region->entry ||
            (uintptr_t)a.data % snapshot_page || a.len <= 0 || region->width <= 0 ||
            (uint64_t)a.len > region->usable / (uint64_t)region->width)
            continue;
        const size_t pages = (size_t)a.len * (size_t)region->width / snapshot_page;
        if (pages < 2) continue;
        bool overlap = false;
        const uintptr_t base = (uintptr_t)a.data;
        const uintptr_t end = base + pages * snapshot_page;
        for (size_t j = 0; j < i; ++j) {
            const SnapshotTable *span = &snapshot_tables[j];
            if (span->pages && base < span->base + span->pages * snapshot_page && span->base < end) {
                overlap = true;
                break;
            }
        }
        if (overlap) continue;
        SnapshotTable *table = &snapshot_tables[i];
        *table = (SnapshotTable){.base = base, .pages = pages, .rows = a.len, .width = region->width};
        if (track) {
            table->access = calloc(pages, sizeof *table->access);
            SPARSE_REQUIRE(table->access);
        }
    }
}

static size_t snapshot_number(char *out, size_t number) {
    char digits[24];
    size_t count = 0;
    do { digits[count++] = '0' + number % 10; number /= 10; } while (number);
    for (size_t i = 0; i < count; ++i) out[i] = digits[count - 1 - i];
    return count;
}

static _Noreturn void snapshot_miss(size_t table, size_t page) {
    char log[84] = "LOWER_COW_MISS ";
    size_t n = sizeof("LOWER_COW_MISS ") - 1;
    n += snapshot_number(log + n, table);
    log[n++] = ' ';
    n += snapshot_number(log + n, page);
    log[n++] = '\n';
    if (write(STDERR_FILENO, log, n) != (ssize_t)n) _exit(92);
    _exit(0);
}

static bool snapshot_is_hole(size_t table, size_t page) {
    for (size_t i = 0; i < snapshot_range_count; ++i) {
        const SnapshotRange *range = &snapshot_ranges[i];
        if (range->table == table && page >= range->first && page < range->end) return true;
    }
    return false;
}

static void snapshot_fault(int sig, siginfo_t *info, void *argument) {
    const uintptr_t address = (uintptr_t)info->si_addr;
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        const SnapshotTable *table = &snapshot_tables[i];
        if (!table->pages || address < table->base) continue;
        const size_t page = (address - table->base) / snapshot_page;
        if (page >= table->pages) continue;
        if (snapshot_guard && snapshot_is_hole(i, page)) snapshot_miss(i, page);
        if (!snapshot_tracking) break;
        const ucontext_t *machine = argument;
        const bool writing = (machine->uc_mcontext.gregs[REG_ERR] & 2) != 0;
        const sig_atomic_t access = writing ? 3 : 1;
        if ((table->access[page] & access) != access) {
            table->access[page] |= access;
            const int protection = writing ? PROT_READ | PROT_WRITE : PROT_READ;
            if (mprotect((void *)(table->base + page * snapshot_page), snapshot_page, protection)) _exit(90);
            return;
        }
        break;
    }
    if (snapshot_previous.sa_handler == SIG_DFL || snapshot_previous.sa_handler == SIG_IGN) {
        if (sigaction(sig, &snapshot_previous, NULL)) _exit(91);
    } else if (snapshot_previous.sa_flags & SA_SIGINFO) {
        snapshot_previous.sa_sigaction(sig, info, argument);
    } else {
        snapshot_previous.sa_handler(sig);
    }
}

static void snapshot_handler(void) {
    struct sigaction action = {.sa_sigaction = snapshot_fault, .sa_flags = SA_SIGINFO};
    SPARSE_REQUIRE(sigemptyset(&action.sa_mask) == 0);
    SPARSE_REQUIRE(sigaction(SIGSEGV, &action, &snapshot_previous) == 0);
    snapshot_active = true;
}

static void snapshot_track(bool child) {
    snapshot_handler();
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        const SnapshotTable *table = &snapshot_tables[i];
        if (!table->pages) continue;
        if (!child) for (size_t j = 0; j < table->pages; ++j) table->access[j] = 1;
        SPARSE_REQUIRE(mprotect((void *)table->base, table->pages * snapshot_page,
                                child ? PROT_NONE : PROT_READ) == 0);
    }
}

static void snapshot_dump(char side) {
    if (!snapshot_tracking || !snapshot_active) return;
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        const SnapshotTable *table = &snapshot_tables[i];
        if (!table->pages) continue;
        SPARSE_REQUIRE(mprotect((void *)table->base, table->pages * snapshot_page, PROT_READ | PROT_WRITE) == 0);
    }
    SPARSE_REQUIRE(sigaction(SIGSEGV, &snapshot_previous, NULL) == 0);
    snapshot_active = false;
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        SnapshotTable *table = &snapshot_tables[i];
        if (!table->pages) continue;
        fprintf(stderr, "LOWER_COW_TABLE %c %zu %zu %zu %" PRId64 " %" PRId64 "\n",
                side, i, snapshot_page, table->pages, table->rows, table->width);
        for (size_t first = 0; first < table->pages;) {
            const sig_atomic_t access = table->access[first];
            size_t end = first + 1;
            while (end < table->pages && table->access[end] == access) ++end;
            if (access && (side == 'W' || (access & 2)))
                fprintf(stderr, "LOWER_COW_RANGE %c %zu %zu %zu %d\n", side, i, first, end, (int)access);
            first = end;
        }
        free((void *)table->access);
        table->access = NULL;
    }
}

static bool snapshot_plan(const char *path) {
    FILE *file = path ? fopen(path, "re") : NULL;
    if (!file) return false;
    size_t first, end, pages;
    unsigned table;
    int64_t rows, width;
    int read;
    bool valid = true;
    while ((read = fscanf(file, "%u %zu %" SCNd64 " %" SCNd64 " %zu %zu",
                           &table, &pages, &rows, &width, &first, &end)) == 6) {
        if (snapshot_range_count == sizeof snapshot_ranges / sizeof *snapshot_ranges ||
            table >= DELTA_TABLES || pages != snapshot_tables[table].pages ||
            rows != snapshot_tables[table].rows || width != snapshot_tables[table].width ||
            first >= end || end > pages) { valid = false; break; }
        if (snapshot_range_count) {
            const SnapshotRange *previous = &snapshot_ranges[snapshot_range_count - 1];
            if (table < previous->table || (table == previous->table && first < previous->end)) {
                valid = false;
                break;
            }
        }
        snapshot_ranges[snapshot_range_count++] = (SnapshotRange){table, first, end};
    }
    valid = valid && read == EOF && !ferror(file) && snapshot_range_count;
    fclose(file);
    if (!valid) snapshot_range_count = 0;
    return valid;
}

static void snapshot_parent_restore(void) {
    for (size_t i = 0; i < snapshot_restorable; ++i) {
        const SnapshotRange *range = &snapshot_ranges[i];
        const uintptr_t base = snapshot_tables[range->table].base + range->first * snapshot_page;
        SPARSE_REQUIRE(madvise((void *)base, (range->end - range->first) * snapshot_page, MADV_DOFORK) == 0);
    }
    snapshot_restorable = 0;
}

static void snapshot_setup(GRef p, GRef c) {
    snapshot_tracking = !strcmp(lower_batch, "compile-track");
    const bool omit = !strcmp(lower_batch, "compile-omit") || !strcmp(lower_batch, "compile-idle-omit");
    if (snapshot_tracking || omit) snapshot_layout(p, c, snapshot_tracking);
    if (omit && snapshot_plan(getenv("GOOSE_LOWER_COW_PLAN"))) {
        const uint64_t began = delta_ns();
        size_t pages = 0;
        for (size_t i = 0; i < snapshot_range_count; ++i) {
            const SnapshotRange *range = &snapshot_ranges[i];
            const uintptr_t base = snapshot_tables[range->table].base + range->first * snapshot_page;
            const size_t count = range->end - range->first;
            if (madvise((void *)base, count * snapshot_page, MADV_DONTFORK) != 0) {
                snapshot_parent_restore();
                snapshot_range_count = 0;
                break;
            }
            ++snapshot_restorable;
            pages += count;
        }
        fprintf(stderr, "LOWER_COW_OMIT %zu %zu %" PRIu64 "\n", snapshot_range_count, pages, delta_ns() - began);
    }
    if (!strncmp(lower_batch, "compile-idle", strlen("compile-idle")))
        SPARSE_REQUIRE(pipe2(snapshot_pipe, O_CLOEXEC) == 0);
}

static void snapshot_parent(pid_t child) {
    snapshot_parent_restore();
    if (snapshot_pipe[0] >= 0) { close(snapshot_pipe[0]); snapshot_pipe[0] = -1; }
    if (child > 0 && snapshot_tracking) snapshot_track(false);
}

static void snapshot_child(void) {
    if (snapshot_tracking) snapshot_track(true);
    if (snapshot_range_count) {
        snapshot_guard = true;
        snapshot_handler();
        for (size_t i = 0; i < snapshot_range_count; ++i) {
            const SnapshotRange *range = &snapshot_ranges[i];
            const uintptr_t base = snapshot_tables[range->table].base + range->first * snapshot_page;
            const size_t bytes = (range->end - range->first) * snapshot_page;
            SPARSE_REQUIRE(mmap((void *)base, bytes, PROT_NONE,
                                MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == (void *)base);
        }
        if (getenv("GOOSE_LOWER_COW_REJECT")) {
            const SnapshotRange *range = &snapshot_ranges[0];
            const uintptr_t base = snapshot_tables[range->table].base + range->first * snapshot_page;
            (void)*(volatile const unsigned char *)base;
        }
    }
    if (snapshot_pipe[0] >= 0) {
        close(snapshot_pipe[1]);
        char byte;
        ssize_t result;
        do { result = read(snapshot_pipe[0], &byte, 1); } while (result < 0 && errno == EINTR);
        SPARSE_REQUIRE(result == 0);
        _exit(0);
    }
}
