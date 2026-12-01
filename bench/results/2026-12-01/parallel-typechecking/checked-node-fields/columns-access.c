/* Checked attributes cover the common first writes. The other fields stay
   in the shared syntax row until a checker actually rewrites that row. */
typedef struct {
    g_t5 flags;
    g_t4 type, symbol, scope;
} NodeAttributes;

#define NODE_ROW_COPY UINT32_C(0x80000000)

static struct {
    uintptr_t base;
    size_t bytes, count;
    uint32_t *slots;
    uint64_t *dirty;
    uint8_t *rows;
    NodeAttributes *attributes;
    bool publishing;
    bool projecting;
    size_t publications;
} node_rows;

static const uint8_t node_attribute_offsets[] = {
    offsetof(NodeAttributes, flags), offsetof(NodeAttributes, type),
    offsetof(NodeAttributes, symbol), offsetof(NodeAttributes, scope)
};

static GS_INLINE uint8_t *node_attributes_at(size_t row, unsigned attribute) {
    return (uint8_t *)&node_rows.attributes[row] + node_attribute_offsets[attribute];
}

static GS_INLINE uint8_t *node_row_copy(uint32_t slot) {
    return node_rows.rows + ((size_t)((slot & ~NODE_ROW_COPY) - 1) << 6);
}

static GS_INLINE void node_apply_attributes(g_t17 *value, size_t row, uint32_t slot) {
    const NodeAttributes *attributes = &node_rows.attributes[row];
    if (slot & 1) value->f1 = attributes->flags;
    if (slot & 2) value->f10 = attributes->type;
    if (slot & 4) value->f11 = attributes->symbol;
    if (slot & 8) value->f12 = attributes->scope;
}

static GS_INLINE g_t17 node_read_value(GRef ref) {
    size_t offset = (uintptr_t)ref - node_rows.base;
    const uint8_t *source = g_ptr(ref);
    if (__builtin_expect(offset >= node_rows.bytes, 1)) {
        g_t17 value;
        memcpy(&value, source, sizeof value);
        return value;
    }
    size_t row = offset >> 6;
    uint32_t slot = __atomic_load_n(&node_rows.slots[row], __ATOMIC_ACQUIRE);
    if (slot & NODE_ROW_COPY) source = node_row_copy(slot);
    g_t17 value;
    memcpy(&value, source, sizeof value);
    if (slot && !(slot & NODE_ROW_COPY)) node_apply_attributes(&value, row, slot);
    return value;
}

static GS_INLINE void node_record_dirty(size_t row) {
    node_rows.dirty[row >> 6] |= UINT64_C(1) << (row & 63);
}

static uint8_t *node_materialize(size_t row, uint32_t slot) {
    const uint8_t *original = (const uint8_t *)node_rows.base + (row << 6);
    g_t17 value;
    memcpy(&value, original, sizeof value);
    if (slot) node_apply_attributes(&value, row, slot);
    uint32_t full = NODE_ROW_COPY | (uint32_t)++node_rows.count;
    uint8_t *copy = node_row_copy(full);
    memcpy(copy, &value, sizeof value);
    __atomic_store_n(&node_rows.slots[row], full, __ATOMIC_RELEASE);
    return copy;
}

/* Handwritten protocol readers sometimes hold multiple complete row views.
   Keep the returned address stable. Only publication can project in parallel;
   its first projection of a row is serialized with other first projections. */
static uint8_t *node_project(size_t row) {
    if (node_rows.publishing)
        while (__atomic_test_and_set(&node_rows.projecting, __ATOMIC_ACQUIRE)) {}
    uint32_t slot = __atomic_load_n(&node_rows.slots[row], __ATOMIC_ACQUIRE);
    uint8_t *copy;
    if (slot & NODE_ROW_COPY) {
        copy = node_row_copy(slot);
    } else {
        copy = node_materialize(row, slot);
        ++node_rows.publications;
    }
    if (node_rows.publishing) __atomic_clear(&node_rows.projecting, __ATOMIC_RELEASE);
    return copy;
}

static GS_INLINE uint8_t *node_overlay_read(GRef ref) {
    size_t offset = (uintptr_t)ref - node_rows.base;
    if (__builtin_expect(offset >= node_rows.bytes, 1)) return g_ptr(ref);
    size_t row = offset >> 6;
    uint32_t slot = __atomic_load_n(&node_rows.slots[row], __ATOMIC_ACQUIRE);
    if (!slot) return g_ptr(ref);
    uint8_t *copy = slot & NODE_ROW_COPY ? node_row_copy(slot) : node_project(row);
    return copy + (offset & 63);
}

static GS_INLINE uint8_t *node_write_ptr(GRef ref) {
    size_t offset = (uintptr_t)ref - node_rows.base;
    if (__builtin_expect(offset >= node_rows.bytes, 1)) return g_ptr(ref);
    size_t row = offset >> 6;
    uint32_t slot = node_rows.slots[row];
    if (!slot) node_record_dirty(row);
    uint8_t *copy = slot & NODE_ROW_COPY ? node_row_copy(slot) : node_materialize(row, slot);
    return copy + (offset & 63);
}

static GS_INLINE const uint8_t *node_read_field(GRef address, unsigned shift, int attribute) {
    size_t offset = (uintptr_t)address - node_rows.base;
    if (__builtin_expect(offset >= node_rows.bytes, 1)) return g_ptr(address) + shift;
    size_t row = offset >> 6;
    uint32_t slot = node_rows.slots[row];
    if (slot & NODE_ROW_COPY) return node_row_copy(slot) + shift;
    if (attribute >= 0 && (slot & (1U << attribute))) return node_attributes_at(row, attribute);
    return g_ptr(address) + shift;
}

static GS_INLINE uint8_t *node_write_field(GRef address, unsigned shift, int attribute) {
    if (attribute < 0) return node_write_ptr(address + shift);
    size_t offset = (uintptr_t)address - node_rows.base;
    if (__builtin_expect(offset >= node_rows.bytes, 1)) return g_ptr(address) + shift;
    size_t row = offset >> 6;
    uint32_t slot = node_rows.slots[row];
    if (slot & NODE_ROW_COPY) return node_row_copy(slot) + shift;
    if (!slot) node_record_dirty(row);
    node_rows.slots[row] = slot | (1U << attribute);
    return node_attributes_at(row, attribute);
}

static GS_INLINE int node_scalar_attribute(unsigned shift, unsigned width) {
    if (width == 8) return shift == 8 ? 0 : -1;
    switch (shift) {
    case 48: return 1;
    case 52: return 2;
    case 56: return 3;
    default: return -1;
    }
}

static GS_INLINE const uint8_t *node_read_scalar(GRef ref, unsigned width) {
    size_t offset = (uintptr_t)ref - node_rows.base;
    if (__builtin_expect(offset >= node_rows.bytes, 1)) return g_ptr(ref);
    unsigned shift = offset & 63;
    int attribute = node_scalar_attribute(shift, width);
    /* A narrower ref into a wide attribute needs its old half as well. */
    if (attribute < 0 && shift < 16 && shift + width > 8) return node_overlay_read(ref);
    return node_read_field(ref - shift, shift, attribute);
}

static GS_INLINE uint8_t *node_write_scalar(GRef ref, unsigned width) {
    size_t offset = (uintptr_t)ref - node_rows.base;
    if (__builtin_expect(offset >= node_rows.bytes, 1)) return g_ptr(ref);
    unsigned shift = offset & 63;
    return node_write_field(ref - shift, shift, node_scalar_attribute(shift, width));
}
