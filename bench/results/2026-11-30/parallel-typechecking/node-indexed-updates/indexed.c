/* Resolve a typed node read while the element index is still available. */
static int node_indexed_reads;

static GS_INLINE GRef node_indexed_element(const GArray *array, int64_t index) {
    size_t offset = (size_t)index << PRIVATE_ROW_SHIFT;
    GRef ref = (GRef)((uintptr_t)array->data + offset);
    if (__builtin_expect(node_overlay_bytes != 0, 0)) {
        if (!node_indexed_reads) return g_ref(node_overlay_read(ref));
        if (node_row_order && (uintptr_t)array->data == node_overlay_base &&
            offset < node_overlay_bytes) {
            if (node_row_bias) return ref + node_row_bias[index];
            uint32_t slot = node_row_slots[index];
            if (slot) return g_ref(node_overlay_data + ((size_t)(slot - 1) << PRIVATE_ROW_SHIFT));
            return ref;
        }
        return g_ref(node_overlay_read(ref));
    }
    return ref;
}

static GS_INLINE GRef node_indexed_unchecked(GRef array, int64_t index) {
    return node_indexed_element((const GArray *)g_ptr(array), index);
}

static GS_INLINE GRef node_indexed_at(GRef array, int64_t index, const char *file, int line) {
    const GArray *rows = (const GArray *)g_ptr(array);
    if ((uint64_t)index >= (uint64_t)rows->len) g_index_fail(index, rows->len, file, line);
    return node_indexed_element(rows, index);
}
