/* Encode the ordinary node delta directly from syntax and checked attributes.
 * Encoders only read the attributes after the checker has returned. */
static void first_pack_dense_nodes(const first_SparseBefore *before, first_SparseDiff *diff) {
    const size_t count = dense_node_bytes >> 6;
    const size_t rows_per_page = first_native_page >> 6;
    const g_t17 *rows = (const g_t17 *)dense_node_base;
    SPARSE_REQUIRE(before->first == dense_node_base && before->watch == (int64_t)count &&
                   diff->width == 64 && count <= UINT32_MAX && rows_per_page);
    uint64_t start = first_delta_ns();
    size_t syntax_pages = 0, attributes_only = 0, checked_pages_without_syntax = 0;
    for (size_t from = 0; from < count; from += rows_per_page) {
        const g_t17 *saved = (const g_t17 *)first_sparse_original_page(before, from / rows_per_page);
        syntax_pages += saved != NULL;
        size_t after = from + rows_per_page;
        if (after > count) after = count;
        bool edited = false;
        for (size_t i = from; i < after; ++i) {
            const g_t17 *raw = &rows[i];
            const g_t17 *old = saved ? &saved[i - from] : raw;
            if (saved && !first_dense_matches(raw, old)) {
                fprintf(stderr, "LIVE_DENSE_UNTRACKED_ATTRIBUTES %zu\n", i);
                _exit(96);
            }
            const DenseAttributes *fields = &dense_attributes[i];
            bool attributes = raw->f1 != fields->flags || raw->f10 != fields->type ||
                              raw->f11 != fields->symbol || raw->f12 != fields->scope;
            bool syntax = saved && memcmp(raw, old, sizeof *raw) != 0;
            if (!attributes && !syntax) continue;
            g_t17 result = *raw;
            result.f1 = fields->flags;
            result.f10 = fields->type;
            result.f11 = fields->symbol;
            result.f12 = fields->scope;
            uint32_t node = (uint32_t)i;
            first_sparse_copy(&node, sizeof node);
            first_sparse_node_record((const uint8_t *)old, (const uint8_t *)&result,
                                     first_pack_live_nodes, T_P_nodes, node);
            ++diff->count;
            ++first_packet_writer->changed;
            attributes_only += attributes && !syntax;
            edited = true;
        }
        checked_pages_without_syntax += edited && !saved;
    }
    fprintf(stderr, "LIVE_DENSE_FIELDS_FUSED %" PRId64 " %zu %zu %zu %" PRIu64 "\n",
            diff->count, attributes_only, syntax_pages, checked_pages_without_syntax,
            first_delta_ns() - start);
}
