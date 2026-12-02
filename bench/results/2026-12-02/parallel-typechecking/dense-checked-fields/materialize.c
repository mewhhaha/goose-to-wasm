/* This path omits the node table from the copied image. Its complete original
 * contents remain available at the same address in this fork. All other
 * input tables retain their existing guards. */
static void first_dense_begin(void) {
    const first_SparseBefore *node = &first_sparse_before[T_P_nodes];
    SPARSE_REQUIRE(node->width == 64 && node->watch == node->array.len && node->watch > 0);
    SPARSE_REQUIRE(!first_worker_replica[T_P_nodes].keep && !node->mirror);
    SPARSE_REQUIRE(!dense_node_bytes && node->first == (uintptr_t)node->array.data);
    const size_t count = (size_t)node->watch;
    const size_t bytes = count * sizeof *dense_attributes;
    uint64_t start = first_delta_ns();
    dense_attributes = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (dense_attributes == MAP_FAILED) _exit(96);
    const g_t17 *rows = (const g_t17 *)node->array.data;
    for (size_t i = 0; i < count; ++i)
        dense_attributes[i] = (DenseAttributes){rows[i].f1, rows[i].f10, rows[i].f11, rows[i].f12};
    dense_node_base = (uintptr_t)rows;
    dense_node_bytes = count * sizeof *rows;
    fprintf(stderr, "LIVE_DENSE_FIELDS_BEGIN %zu %zu %" PRIu64 "\n", count, bytes, first_delta_ns() - start);
}

static bool first_dense_matches(const g_t17 *row, const g_t17 *other) {
    return row->f1 == other->f1 && row->f10 == other->f10 && row->f11 == other->f11 && row->f12 == other->f12;
}

static void first_dense_materialize(void) {
    const first_SparseBefore *node = &first_sparse_before[T_P_nodes];
    const size_t count = dense_node_bytes >> 6;
    const size_t rows_per_page = first_native_page >> 6;
    g_t17 *rows = (g_t17 *)dense_node_base;
    uint64_t start = first_delta_ns();
    size_t changed = 0, syntax_pages = 0, checked_pages = 0;
    for (size_t from = 0; from < count; from += rows_per_page) {
        size_t after = from + rows_per_page;
        if (after > count) after = count;
        const g_t17 *original = (const g_t17 *)first_sparse_original_page(node, from / rows_per_page);
        if (original) {
            ++syntax_pages;
            for (size_t i = from; i < after; ++i) {
                if (first_dense_matches(&rows[i], &original[i - from])) continue;
                fprintf(stderr, "LIVE_DENSE_UNTRACKED_ATTRIBUTES %zu\n", i);
                _exit(96);
            }
        }
        bool edited = false;
        for (size_t i = from; i < after; ++i) {
            const DenseAttributes *attributes = &dense_attributes[i];
            g_t17 *row = &rows[i];
            if (row->f1 == attributes->flags && row->f10 == attributes->type &&
                row->f11 == attributes->symbol && row->f12 == attributes->scope) continue;
            row->f1 = attributes->flags;
            row->f10 = attributes->type;
            row->f11 = attributes->symbol;
            row->f12 = attributes->scope;
            ++changed;
            edited = true;
        }
        checked_pages += edited;
    }
    SPARSE_REQUIRE(munmap(dense_attributes, count * sizeof *dense_attributes) == 0);
    dense_attributes = NULL;
    dense_node_bytes = 0;
    fprintf(stderr, "LIVE_DENSE_FIELDS_END %zu %zu %zu %" PRIu64 "\n",
            changed, syntax_pages, checked_pages, first_delta_ns() - start);
}
