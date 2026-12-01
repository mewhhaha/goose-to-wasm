/* Capture each changed prefix node's original value from the paused launch
   image. The tags and original rows follow packet order, including gaps
   reserved by the final range when it crosses into the suffix. */
static void save_build_node_base(uint64_t offset, size_t size) {
    if (!build_node_base) return;
    const DeltaBefore *before = &delta_before[T_P_nodes];
    const uint64_t end = (uint64_t)before->array.len * sizeof(LiveNode);
    if (offset >= end) return;
    if (size > end - offset) size = end - offset;
    SPARSE_REQUIRE(build_tags_written <= (DELTA_LIMIT - size) / sizeof(LiveNode));
    if (!delta_pread(delta_parent_mem, build_node_base + build_tags_written * sizeof(LiveNode),
                     size, (off_t)(uintptr_t)(before->array.data + offset))) _exit(7);
}

typedef struct {
    int64_t id;
    LiveNode merged;
} BuildNodePatch;

static BuildNodePatch *staged_patches;
static size_t staged_patch_count;

static int merge_build_node(LiveNode *out, const LiveNode *worker, const LiveNode *base,
                            const uint8_t *prior) {
    uint8_t *result = (uint8_t *)out;
    const uint8_t *after = (const uint8_t *)worker, *before = (const uint8_t *)base;
    for (size_t field = 0; field < LF_COUNT; ++field) {
        const size_t at = live_fields[field].offset, width = live_fields[field].width;
        const uint8_t *source = prior;
        if (memcmp(after + at, before + at, width)) {
            if (memcmp(prior + at, before + at, width) && memcmp(prior + at, after + at, width))
                return (int)field;
            source = after;
        }
        memcpy(result + at, source + at, width);
    }
    return -1;
}

static void stage_node_patches(GRef p, GRef c) {
    const size_t width = sizeof(LiveNode);
    const uint8_t *packet = (const uint8_t *)build_packet;
    const size_t length = build_packet->size;
    const int64_t cut = build_meta->cut[T_P_nodes];
    size_t cursor = build_meta->table_offset[T_P_nodes], tag = 0;
    if (length > DELTA_LIMIT || cursor > length || length - cursor < sizeof(DeltaTable) || cut < 0)
        return;
    DeltaTable table;
    memcpy(&table, packet + cursor, sizeof table);
    cursor += sizeof table;
    if (table.width != (int64_t)width || table.count < cut) return;
    const OwnerRows coordinator = owner_table(p, c, T_P_nodes);
    staged_patches = malloc((DELTA_LIMIT / width) * sizeof *staged_patches);
    SPARSE_REQUIRE(staged_patches);
    size_t conflicts[LF_COUNT] = {0};
    size_t mapped = 0, missing = 0, total = 0;
    uint64_t last = 0;
    for (uint64_t range = 0; range < table.ranges; ++range) {
        if (length - cursor < sizeof(DeltaRange)) goto reject;
        DeltaRange record;
        memcpy(&record, packet + cursor, sizeof record);
        cursor += sizeof record;
        if (record.offset < last || record.size > length - cursor || record.size % width ||
            record.offset % width || record.offset > UINT64_MAX - record.size) goto reject;
        last = record.offset + record.size;
        for (size_t at = 0; at < record.size; at += width, ++tag) {
            const int64_t w = (int64_t)((record.offset + at) / width);
            if (w >= cut) continue;
            total++;
            const int64_t id = build_prefix_id(O_NODES, w);
            if (id < 0 || id >= coordinator.len || tag >= DELTA_LIMIT / width) {
                missing++;
                continue;
            }
            LiveNode worker, base;
            memcpy(&worker, packet + cursor + at, width);
            memcpy(&base, build_node_base + tag * width, width);
            if (!translate_projected_node((uint8_t *)&worker, build_node_tags[tag]) ||
                !translate_projected_node((uint8_t *)&base, live_node_tags(&base))) {
                missing++;
                continue;
            }
            mapped++;
            BuildNodePatch patch = {.id = id};
            const int conflict = merge_build_node(&patch.merged, &worker, &base,
                                                  owner_row(coordinator, id, width));
            if (conflict >= 0) {
                conflicts[conflict]++;
                if (conflicts[conflict] <= 2)
                    fprintf(stderr, "LIVE_BUILD_NODE_MERGE_CONFLICT %d %" PRId64 " %" PRId64 "\n",
                            conflict, w, id);
                continue;
            }
            staged_patches[staged_patch_count++] = patch;
        }
        cursor += record.size;
    }
    for (size_t field = 0; field < LF_COUNT; ++field)
        if (conflicts[field])
            fprintf(stderr, "LIVE_BUILD_NODE_MERGE_CONFLICTS %zu %zu\n", field, conflicts[field]);
    fprintf(stderr, "LIVE_BUILD_NODE_MERGE_STAGE %zu %zu %zu %zu\n",
            total, mapped, missing, staged_patch_count);
    return;
reject:
    free(staged_patches);
    staged_patches = NULL;
    staged_patch_count = 0;
    fputs("LIVE_BUILD_NODE_MERGE_REJECT\n", stderr);
}

static void audit_node_patches(GRef p, GRef c) {
    if (!staged_patches) return;
    const OwnerRows ordered = owner_table(p, c, T_P_nodes);
    size_t equal = 0, different = 0, changed[LF_COUNT] = {0};
    for (size_t i = 0; i < staged_patch_count; ++i) {
        const BuildNodePatch *patch = &staged_patches[i];
        if (patch->id >= ordered.len) continue;
        const uint8_t *row = owner_row(ordered, patch->id, sizeof(LiveNode));
        const uint8_t *test = (const uint8_t *)&patch->merged;
        if (!memcmp(row, test, sizeof(LiveNode))) {
            equal++;
            continue;
        }
        for (size_t f = 0; f < LF_COUNT; ++f) {
            const size_t at = live_fields[f].offset;
            if (memcmp(row + at, test + at, live_fields[f].width)) changed[f]++;
        }
        if (different++ < 10)
            fprintf(stderr, "LIVE_BUILD_NODE_MERGE_DIFFERENT %" PRId64 "\n", patch->id);
    }
    for (size_t f = 0; f < LF_COUNT; ++f)
        if (changed[f]) fprintf(stderr, "LIVE_BUILD_NODE_MERGE_FIELD %zu %zu\n", f, changed[f]);
    fprintf(stderr, "LIVE_BUILD_NODE_MERGE_COMPARE %zu %zu %zu\n",
            equal, different, staged_patch_count);
    free(staged_patches);
    staged_patches = NULL;
    staged_patch_count = 0;
}
