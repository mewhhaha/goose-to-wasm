/* The alternate checker reads the parsed fields at their original offsets.
 * Each inherited node has one direct address for its four checked fields. */
_Static_assert(sizeof(g_t17) == 64 && offsetof(g_t17, f1) == 8 &&
               offsetof(g_t17, f10) == 48 && offsetof(g_t17, f11) == 52 &&
               offsetof(g_t17, f12) == 56 && offsetof(g_t17, f13) == 60,
               "frozen generated Node layout");
typedef struct {
    g_t5 flags;
    g_t4 type, symbol, scope;
} DenseAttributes;

static DenseAttributes *dense_attributes;
static uintptr_t dense_node_base;
static size_t dense_node_bytes;

static GS_INLINE uint8_t *dense_field(uint8_t *address, unsigned node_field, unsigned checked_field) {
    size_t offset = (uintptr_t)address - dense_node_base;
    if (offset >= dense_node_bytes) return address + node_field;
    return (uint8_t *)&dense_attributes[offset >> 6] + checked_field;
}

static GS_INLINE g_t17 dense_node_read(uint8_t *address) {
    g_t17 value;
    memcpy(&value, address, sizeof value);
    size_t offset = (uintptr_t)address - dense_node_base;
    if (offset < dense_node_bytes) {
        const DenseAttributes *attributes = &dense_attributes[offset >> 6];
        value.f1 = attributes->flags;
        value.f10 = attributes->type;
        value.f11 = attributes->symbol;
        value.f12 = attributes->scope;
    }
    return value;
}

static GS_INLINE void dense_node_write(uint8_t *address, g_t17 value) {
    size_t offset = (uintptr_t)address - dense_node_base;
    if (offset >= dense_node_bytes) {
        memcpy(address, &value, sizeof value);
        return;
    }
    dense_attributes[offset >> 6] = (DenseAttributes){value.f1, value.f10, value.f11, value.f12};
    const uint8_t *syntax = (const uint8_t *)&value;
    if (memcmp(address, syntax, 8)) memcpy(address, syntax, 8);
    if (memcmp(address + 16, syntax + 16, 32)) memcpy(address + 16, syntax + 16, 32);
    if (memcmp(address + 60, syntax + 60, 4)) memcpy(address + 60, syntax + 60, 4);
}

static GS_INLINE int dense_scalar_offset(size_t offset, size_t width) {
    if (offset >= 8 && offset + width <= 16) return (int)offset - 8;
    if (offset >= 48 && offset + width <= 60) return (int)offset - 40;
    return -1;
}

static GS_INLINE bool dense_crosses_attribute(size_t offset, size_t width) {
    return (offset < 16 && offset + width > 8) || (offset < 60 && offset + width > 48);
}

static GS_INLINE void dense_scalar_read(void *out, uint8_t *address, size_t width) {
    size_t offset = (uintptr_t)address - dense_node_base;
    if (offset < dense_node_bytes) {
        size_t in_row = offset & 63;
        int field = dense_scalar_offset(in_row, width);
        if (field >= 0) {
            memcpy(out, (uint8_t *)&dense_attributes[offset >> 6] + field, width);
            return;
        }
        if (dense_crosses_attribute(in_row, width)) {
            if (in_row + width > 64) _exit(96);
            g_t17 value = dense_node_read(address - in_row);
            memcpy(out, (uint8_t *)&value + in_row, width);
            return;
        }
    }
    memcpy(out, address, width);
}

static GS_INLINE void dense_scalar_write(uint8_t *address, const void *value, size_t width) {
    size_t offset = (uintptr_t)address - dense_node_base;
    if (offset < dense_node_bytes) {
        size_t in_row = offset & 63;
        int field = dense_scalar_offset(in_row, width);
        if (field >= 0) {
            memcpy((uint8_t *)&dense_attributes[offset >> 6] + field, value, width);
            return;
        }
        if (dense_crosses_attribute(in_row, width)) {
            if (in_row + width > 64) _exit(96);
            uint8_t *node = address - in_row;
            g_t17 combined = dense_node_read(node);
            memcpy((uint8_t *)&combined + in_row, value, width);
            dense_node_write(node, combined);
            return;
        }
    }
    memcpy(address, value, width);
}
