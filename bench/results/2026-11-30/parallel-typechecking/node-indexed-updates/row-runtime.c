static bool node_rows_open(size_t bytes) {
    const char *mode = getenv("GOOSE_NATIVE_NODE_ROWS");
    if (!mode) return false;
    bool biased = !strcmp(mode, "bias");
    SPARSE_REQUIRE(biased || !strcmp(mode, "slot"));
    size_t row_count = bytes >> PRIVATE_ROW_SHIFT;
    SPARSE_REQUIRE(row_count < UINT32_MAX);
    node_row_order = malloc(row_count * sizeof *node_row_order);
    SPARSE_REQUIRE(node_row_order);
    if (biased) {
        node_row_bias = calloc(row_count, sizeof *node_row_bias);
        SPARSE_REQUIRE(node_row_bias);
    } else {
        node_row_slots = calloc(row_count, sizeof *node_row_slots);
        SPARSE_REQUIRE(node_row_slots);
    }
    return true;
}

static void node_rows_flush(unsigned char *base) {
    uint64_t began = delta_ns();
    for (size_t i = 0; i < node_overlay_count; i++) {
        size_t row = node_row_order[i];
        memcpy(base + (row << PRIVATE_ROW_SHIFT),
               node_overlay_data + (i << PRIVATE_ROW_SHIFT), PRIVATE_ROW_BYTES);
    }
    free(node_row_order);
    free(node_row_slots);
    free(node_row_bias);
    node_row_order = NULL;
    node_row_slots = NULL;
    node_row_bias = NULL;
    fprintf(stderr, "NATIVE_NODE_ROWS %zu %zu %" PRIu64 "\n", node_overlay_count,
            node_overlay_count << PRIVATE_ROW_SHIFT, delta_ns() - began);
}
