/* Only the coordinator reserves arrays and changes their headers. The
   helper receives three disjoint raw destinations after those updates. */
typedef struct {
    uint8_t *into[3];
    size_t written;
} DirectSegmentWriter;

static const int direct_segment_tables[] = {T_P_nodes, T_P_text, T_P_tokens};
static const BuildRows *const direct_write_segments[] = {
    &projected[0], &build_text.text, &build_text.tokens,
};

static void direct_prepare_segment_writer(GRef p, GRef c, DirectSegmentWriter *writer) {
    for (size_t i = 0; i < DELTA_COUNT(direct_segment_tables); ++i) {
        const BuildRows *rows = direct_write_segments[i];
        const int table = direct_segment_tables[i];
        if (rows->end > rows->first) {
            GRef ref = delta_ref(g_address(p), g_address(c), table);
            g_reserve(ref, 3, -1, 0, rows->width, rows->end);
            g_set_len(ref, 3, -1, 0, rows->end);
        }
        writer->into[i] = (uint8_t *)owner_table(p, c, table).data;
    }
}

static void *direct_segment_writer(void *argument) {
    DirectSegmentWriter *writer = argument;
    for (size_t i = 0; i < DELTA_COUNT(direct_segment_tables); ++i) {
        const BuildRows *rows = direct_write_segments[i];
        size_t bytes = (size_t)(rows->end - rows->first) * rows->width;
        if (bytes) {
            memcpy(writer->into[i] + (size_t)rows->first * rows->width, rows->data, bytes);
            writer->written += bytes;
        }
    }
    for (size_t i = 0; i < staged_patch_count; ++i)
        memcpy(writer->into[0] + (size_t)staged_patches[i].id * 64, &staged_patches[i].merged, 64);
    writer->written += staged_patch_count * 64;
    return NULL;
}
