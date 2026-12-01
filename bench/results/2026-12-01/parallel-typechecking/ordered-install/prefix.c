typedef struct {
    uint32_t id;
    uint16_t table, width;
} DirectPrefixRecord;

static bool direct_prefix_selected(int table) {
    switch (table) {
    case T_P_types:
    case T_P_symbols:
    case T_P_node_extras:
    case T_C_scopes:
    case T_C_variables:
    case T_C_variable_lookup:
    case T_C_environments:
    case T_C_environment_heads:
    case T_C_syntax_nodes:
    case T_C_syntax_lookup:
    case T_C_node_nonnegative:
    case T_C_backedges:
    case T_P_builtin_symbols:
        return true;
    default:
        return false;
    }
}

static void capture_direct_prefix(int table, const uint8_t *current, const uint8_t *original,
                                  size_t offset, size_t size, int64_t count, int64_t width) {
    static int last_table = -1;
    static int64_t last_row = -1;
    if (!build_meta->prefix_record || build_meta->prefix_overflow || !direct_prefix_selected(table))
        return;
    if (width <= 0 || width > 256 || offset + size > (uint64_t)count * (uint64_t)width) {
        build_meta->prefix_overflow = true;
        return;
    }
    if (table != last_table) {
        last_table = table;
        last_row = -1;
    }
    const int64_t start = (int64_t)(offset / (size_t)width);
    int64_t end = (int64_t)((offset + size - 1) / (size_t)width);
    if (end >= build_meta->cut[table]) end = build_meta->cut[table] - 1;
    for (int64_t row = start > last_row ? start : last_row + 1; row <= end; ++row) {
        uint8_t before[256];
        size_t pos = (size_t)row * (size_t)width;
        if (row > UINT32_MAX || !delta_pread(delta_parent_mem, before, (size_t)width,
                                              (off_t)(uintptr_t)(original + pos))) {
            build_meta->prefix_overflow = true;
            return;
        }
        last_row = row;
        if (!memcmp(before, current + pos, (size_t)width)) continue;
        const size_t bytes = sizeof(DirectPrefixRecord) + (size_t)width * 2;
        if (bytes > sizeof build_meta->prefix_data - build_meta->prefix_bytes) {
            build_meta->prefix_overflow = true;
            return;
        }
        uint8_t *out = build_meta->prefix_data + build_meta->prefix_bytes;
        DirectPrefixRecord record = {(uint32_t)row, (uint16_t)table, (uint16_t)width};
        memcpy(out, &record, sizeof record);
        memcpy(out + sizeof record, before, (size_t)width);
        memcpy(out + sizeof record + width, current + pos, (size_t)width);
        build_meta->prefix_bytes += bytes;
    }
}
