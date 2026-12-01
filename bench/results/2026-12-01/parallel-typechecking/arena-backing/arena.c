#include <fcntl.h>
#include <stdbool.h>

/* The generated compiler's measured table-to-region plan. These slots
   belong to the main driver and checker frames on the frozen workload. */
typedef struct {
    size_t table;
    int64_t slot;
    size_t pages;
    uint8_t *written;
} ArenaPlan;

static ArenaPlan arena_plan[] = {
    {.table = 4, .slot = 52},   /* Program.nodes */
    {.table = 5, .slot = 53},   /* Program.types */
    {.table = 10, .slot = 54},  /* Program.symbols */
    {.table = 37, .slot = 101}, /* Checker.effect_lists */
    {.table = 55, .slot = 90},  /* Checker.node_nonnegative */
};

typedef struct {
    const GRegion *region;
    uint8_t *address;
    size_t bytes;
    off_t offset;
} ArenaExtent;

enum { ARENA_WINDOW = 2 * 1024 * 1024, ARENA_MAX_EXTENTS = 512 };
static ArenaExtent arena_extents[ARENA_MAX_EXTENTS];
static size_t arena_extent_count, arena_file_bytes;
static GRegion *arena_owner;
static int arena_fd = -1;
static bool arena_frozen;

static void arena_dispose(void) {
    for (size_t i = 0; i < sizeof arena_plan / sizeof *arena_plan; ++i) {
        free(arena_plan[i].written);
        arena_plan[i].written = NULL;
    }
    if (arena_fd >= 0) close(arena_fd);
    arena_fd = -1;
}

static ArenaPlan *arena_plan_table(size_t table) {
    for (size_t i = 0; i < sizeof arena_plan / sizeof *arena_plan; ++i)
        if (arena_plan[i].table == table) return &arena_plan[i];
    return NULL;
}

static void arena_begin(void) {
    const char *path = getenv("GOOSE_NATIVE_LIVE_ARENAS");
    if (!path) return;
    FILE *input = fopen(path, "r");
    if (!input) return;
    ArenaPlan *table = NULL;
    bool valid = true;
    char kind;
    size_t first, end;
    int fields;
    while ((fields = fscanf(input, " %c %zu %zu", &kind, &first, &end)) == 3) {
        if (kind == 'T') {
            table = arena_plan_table(first);
            if (!table || table->written || !end || end > ((size_t)1 << 20)) {
                valid = false;
                break;
            }
            table->pages = end;
            table->written = calloc(end, 1);
            if (!table->written) { valid = false; break; }
        } else if (table && first < end && end <= table->pages && (kind == 'R' || kind == 'W')) {
            if (kind == 'W') memset(table->written + first, 1, end - first);
        } else {
            valid = false;
            break;
        }
    }
    valid &= fields == EOF && !ferror(input);
    fclose(input);
    if (valid) arena_fd = memfd_create("goose-checker-arenas", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (arena_fd < 0) { arena_dispose(); return; }
    arena_owner = g_regions;
    if (atexit(arena_dispose)) g_panic("cannot register arena cleanup");
}

static size_t arena_window_end(uintptr_t base, size_t page, size_t first, size_t end) {
    uintptr_t address = base + first * page;
    size_t count = (ARENA_WINDOW - (address & (ARENA_WINDOW - 1))) / page;
    size_t limit = first + count;
    return limit < end ? limit : end;
}

static bool arena_map_extent(GRegion *region, uint8_t *address, size_t bytes) {
    if (arena_extent_count == ARENA_MAX_EXTENTS) return false;
    size_t offset = ((arena_file_bytes + ARENA_WINDOW - 1) & ~(size_t)(ARENA_WINDOW - 1)) +
                    ((uintptr_t)address & (ARENA_WINDOW - 1));
    if (bytes > INT64_MAX - offset || ftruncate(arena_fd, (off_t)(offset + bytes))) return false;
    void *mapping = mmap(address, bytes, PROT_READ | PROT_WRITE,
                         MAP_SHARED | MAP_FIXED, arena_fd, (off_t)offset);
    if (mapping == MAP_FAILED) return false;
    if (bytes >= ARENA_WINDOW) (void)madvise(mapping, bytes, MADV_HUGEPAGE);
    arena_extents[arena_extent_count++] = (ArenaExtent){region, address, bytes, (off_t)offset};
    arena_file_bytes = offset + bytes;
    return true;
}

static void arena_map_region(GRegion *region) {
    if (arena_fd < 0 || arena_frozen || g_regions != arena_owner) return;
    const size_t page = gs_page_size;
    if (!page || ARENA_WINDOW % page) return;
    const int64_t slot = region - g_regions;
    for (size_t i = 0; i < sizeof arena_plan / sizeof *arena_plan; ++i) {
        const ArenaPlan *table = &arena_plan[i];
        if (table->slot != slot || !table->written || table->pages > region->usable / page) continue;
        const uintptr_t base = (uintptr_t)region->base;
        for (size_t at = 0; at < table->pages;) {
            size_t end = arena_window_end(base, page, at, table->pages);
            if (!memchr(table->written + at, 1, end - at)) { at = end; continue; }
            while (end < table->pages) {
                size_t next = arena_window_end(base, page, end, table->pages);
                if (!memchr(table->written + end, 1, next - end)) break;
                end = next;
            }
            if (!arena_map_extent(region, region->base + at * page, (end - at) * page))
                return;
            at = end;
        }
    }
}
