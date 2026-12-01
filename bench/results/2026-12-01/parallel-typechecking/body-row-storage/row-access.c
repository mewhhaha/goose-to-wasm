/* Canonical addresses remain stable. Only rows with private changes acquire a
   slot. An offset inside a row may address a scalar field through a Goose ref. */
static struct {
    uintptr_t base;
    size_t bytes, count;
    uint32_t *slots;
    uint64_t *dirty;
    uint8_t *rows;
} node_rows;

static GS_INLINE uint8_t *node_overlay_read(GRef ref) {
    size_t offset = (uintptr_t)ref - node_rows.base;
    if (__builtin_expect(offset >= node_rows.bytes, 1)) return g_ptr(ref);
    uint32_t slot = node_rows.slots[offset >> 6];
    return slot ? node_rows.rows + ((size_t)(slot - 1) << 6) + (offset & 63) : g_ptr(ref);
}

static GS_INLINE uint8_t *node_write_ptr(GRef ref) {
    size_t offset = (uintptr_t)ref - node_rows.base;
    if (__builtin_expect(offset >= node_rows.bytes, 1)) return g_ptr(ref);
    size_t row = offset >> 6;
    uint32_t slot = node_rows.slots[row];
    if (!slot) {
        slot = (uint32_t)++node_rows.count;
        node_rows.slots[row] = slot;
        node_rows.dirty[row >> 6] |= UINT64_C(1) << (row & 63);
        memcpy(node_rows.rows + ((size_t)(slot - 1) << 6),
               (const void *)(node_rows.base + (row << 6)), 64);
    }
    return node_rows.rows + ((size_t)(slot - 1) << 6) + (offset & 63);
}
