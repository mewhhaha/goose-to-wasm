static bool direct_segments_active, direct_segments_valid;
static OwnerRows direct_node_prefix, direct_token_prefix;

static const uint8_t *direct_read_segment_row(int table, int64_t id, int64_t width) {
    if (table == T_P_tokens) return staged_token(direct_token_prefix, &build_text.tokens, id);
    if (table != T_P_nodes || id < 0 || width != 64) return NULL;
    if (id >= direct_node_prefix.len) return build_append_row(&projected[0], id);
    size_t first = 0, last = staged_patch_count;
    while (first < last) {
        size_t mid = first + (last - first) / 2;
        if (staged_patches[mid].id < id) first = mid + 1;
        else last = mid;
    }
    if (first < staged_patch_count && staged_patches[first].id == id)
        return (const uint8_t *)&staged_patches[first].merged;
    return owner_row(direct_node_prefix, id, 64);
}

static bool direct_prepare_segments(GRef p, GRef c) {
    direct_node_prefix = owner_table(p, c, T_P_nodes);
    direct_token_prefix = owner_table(p, c, T_P_tokens);
    const int tables[] = {T_P_nodes, T_P_text, T_P_tokens};
    const BuildRows *segments[] = {&projected[0], &build_text.text, &build_text.tokens};
    for (size_t i = 0; i < DELTA_COUNT(tables); ++i) {
        const OwnerRows before = owner_table(p, c, tables[i]);
        const BuildRows *segment = segments[i];
        if (!segment->data || segment->first != before.len || segment->end < before.len ||
            segment->width != (size_t)before.width) return false;
        if (tables[i] == T_P_nodes) continue;
        DeltaTable info;
        size_t at;
        if (!direct_packet_table(tables[i], &info, &at)) return false;
        if (!info.ranges) continue;
        DeltaRange record;
        if (build_packet->size - at < sizeof record) return false;
        memcpy(&record, (const uint8_t *)build_packet + at, sizeof record);
        if (record.offset < (uint64_t)build_meta->cut[tables[i]] * segment->width) return false;
    }
    for (size_t i = 0; i < staged_patch_count; ++i) {
        const int64_t id = staged_patches[i].id;
        if (id < 0 || id >= direct_node_prefix.len ||
            (i && staged_patches[i - 1].id >= id)) return false;
    }
    direct_segments_valid = true;
    fprintf(stderr, "LIVE_DIRECT_SEGMENTS %zu %" PRId64 " %" PRId64 "\n",
            staged_patch_count, direct_node_prefix.len, direct_token_prefix.len);
    return true;
}

static size_t direct_publish_segments(GRef p, GRef c) {
    const int tables[] = {T_P_nodes, T_P_text, T_P_tokens};
    const BuildRows *segments[] = {&projected[0], &build_text.text, &build_text.tokens};
    size_t written = 0;
    for (size_t i = 0; i < DELTA_COUNT(tables); ++i) {
        const BuildRows *prefix = segments[i];
        const size_t bytes = (size_t)(prefix->end - prefix->first) * prefix->width;
        if (!bytes) continue;
        const GRef ref = delta_ref(g_address(p), g_address(c), tables[i]);
        g_reserve(ref, 3, -1, 0, prefix->width, prefix->end);
        g_set_len(ref, 3, -1, 0, prefix->end);
        uint8_t *dst = (uint8_t *)owner_table(p, c, tables[i]).data;
        memcpy(dst + (size_t)prefix->first * prefix->width, prefix->data, bytes);
        written += bytes;
    }
    uint8_t *nodes = (uint8_t *)owner_table(p, c, T_P_nodes).data;
    for (size_t i = 0; i < staged_patch_count; ++i)
        memcpy(nodes + (size_t)staged_patches[i].id * 64, &staged_patches[i].merged, 64);
    return written + staged_patch_count * 64;
}
