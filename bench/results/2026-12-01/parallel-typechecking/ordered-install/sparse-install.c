static size_t direct_copy_changed(int table, uint8_t *into, StateRows rows, int64_t prior) {
    const size_t width = (size_t)rows.width;
    const size_t prefix_rows = (size_t)(prior < rows.len ? prior : rows.len);
    const size_t prefix = prefix_rows * width, bytes = (size_t)rows.len * width;
    size_t written = bytes - prefix;
    if (table == T_P_nodes) {
        for (size_t i = 0; i < staged_patch_count; ++i) {
            const size_t at = (size_t)staged_patches[i].id * width;
            memcpy(into + at, rows.data + at, width);
        }
        written += staged_patch_count * width;
    } else if (table != T_P_text && table != T_P_tokens) {
        for (size_t at = 0; at < prefix;) {
            const size_t left = prefix - at, length = left < 4096 ? left : 4096;
            if (memcmp(into + at, rows.data + at, length)) {
                memcpy(into + at, rows.data + at, length);
                written += length;
            }
            at += length;
        }
    }
    memcpy(into + prefix, rows.data + prefix, bytes - prefix);
    return written;
}
