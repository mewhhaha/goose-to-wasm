/* Packed coordinator-owned rows, referenced by their logical node IDs. */
enum { PRIVATE_ROW_BYTES = 64, PRIVATE_ROW_SHIFT = 6 };
static uint32_t *node_row_slots, *node_row_order;
static uintptr_t *node_row_bias;

static GS_INLINE unsigned char *node_row_read(GRef ref, uintptr_t offset) {
    size_t row = offset >> PRIVATE_ROW_SHIFT;
    if (node_row_bias)
        return (unsigned char *)((uintptr_t)ref + node_row_bias[row]);
    uint32_t slot = node_row_slots[row];
    if (!slot) return g_ptr(ref);
    return node_overlay_data + ((size_t)(slot - 1) << PRIVATE_ROW_SHIFT) +
           (offset & (PRIVATE_ROW_BYTES - 1));
}

static GS_NOINLINE unsigned char *node_row_first_write(uintptr_t offset) {
    uint32_t row = (uint32_t)(offset >> PRIVATE_ROW_SHIFT);
    size_t original = (size_t)row << PRIVATE_ROW_SHIFT;
    size_t position = node_overlay_count++;
    unsigned char *copy = node_overlay_data + (position << PRIVATE_ROW_SHIFT);
    const void *source = (const void *)(node_overlay_base + original);
    memcpy(copy, source, PRIVATE_ROW_BYTES);
    node_row_order[position] = row;
    if (node_row_bias)
        node_row_bias[row] = (uintptr_t)copy - (uintptr_t)source;
    else
        node_row_slots[row] = (uint32_t)position + 1;
    return copy + (offset & (PRIVATE_ROW_BYTES - 1));
}

static GS_INLINE unsigned char *node_row_write(GRef ref, uintptr_t offset) {
    size_t row = offset >> PRIVATE_ROW_SHIFT;
    if (node_row_bias) {
        uintptr_t bias = node_row_bias[row];
        if (bias) return (unsigned char *)((uintptr_t)ref + bias);
    } else {
        uint32_t slot = node_row_slots[row];
        if (slot)
            return node_overlay_data + ((size_t)(slot - 1) << PRIVATE_ROW_SHIFT) +
                   (offset & (PRIVATE_ROW_BYTES - 1));
    }
    return node_row_first_write(offset);
}
