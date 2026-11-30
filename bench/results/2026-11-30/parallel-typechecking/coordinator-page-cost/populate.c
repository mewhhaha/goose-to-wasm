/* Pre-fault private copies of a measured prefix in the selected process. */
enum { POPULATE_NONE, POPULATE_NODES, POPULATE_ALL };
static int populate_plan;
static bool populate_in_parent;

typedef struct {
    size_t table, start, end;
} PopulateRange;

static void populate_prefix_pages(void) {
    if (populate_plan == POPULATE_NONE) return;
    uint64_t began = delta_ns();
    size_t pages = 0, ranges = 0;
    for (size_t i = 0; i < sizeof populate_ranges / sizeof *populate_ranges; i++) {
        const PopulateRange item = populate_ranges[i];
        if (populate_plan == POPULATE_NODES && item.table != T_P_nodes) continue;
        const SparseBefore *range = &sparse_before[item.table];
        size_t limit = ((size_t)range->array.len * (size_t)range->width + native_page - 1) / native_page;
        if (item.end > limit) continue;
        uintptr_t at = (uintptr_t)range->array.data & ~(native_page - 1);
        SPARSE_REQUIRE(madvise((void *)(at + item.start * native_page),
                              (item.end - item.start) * native_page, MADV_POPULATE_WRITE) == 0);
        ranges++;
        pages += item.end - item.start;
    }
    native_shared->populate_ns = delta_ns() - began;
    native_shared->populated_pages = pages;
    native_shared->populated_ranges = ranges;
}
