static bool pack_private_node_rows(size_t table, const SparseBefore *before, GArray array,
                                   int policy, SparseDiff *diff) {
    if (table != T_P_nodes || !node_rows.bytes) return false;
    SPARSE_REQUIRE(policy == SPARSE_ROWS && sparse_compact_node(table) &&
                   diff->width == 64 && node_rows.base == (uintptr_t)array.data &&
                   !before->mirror);
    uint64_t start = delta_ns();
    size_t initial = diff->count;
    for (size_t word = 0; word < node_rows.bytes / 4096; ++word) {
        uint64_t mask = node_rows.dirty[word];
        while (mask) {
            uint32_t row = (uint32_t)(word * 64 + (size_t)__builtin_ctzll(mask));
            mask &= mask - 1;
            const uint8_t *original = array.data + (size_t)row * 64;
            const uint8_t *current = node_overlay_read(g_ref(original));
            if (memcmp(original, current, 64) == 0) continue;
            sparse_copy(&row, sizeof row);
            sparse_node_record(original, current, pack_live_nodes, table, row);
            ++diff->count;
            ++packet_writer->changed;
        }
    }
    fprintf(stderr, "LIVE_BODY_ROWS_PACK %zu %zu %" PRIu64 "\n",
            node_rows.count, diff->count - initial, delta_ns() - start);
    pack_mutation_range(table, before, array, policy, diff, NULL, false,
                        node_rows.base + node_rows.bytes, before->limit);
    return true;
}
