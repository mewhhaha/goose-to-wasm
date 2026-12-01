/* Prefix rows remain owned by the coordinator. Keep only the rows written
   by the worker and a dense suffix, all in the prospective ordered ID space. */
typedef struct {
    BuildRows suffix;
    OwnerRows prior;
    uint32_t *ids;
    uint8_t *data;
    size_t count, capacity;
} DirectPatchTable;

static DirectPatchTable direct_patches[DELTA_TABLES];

static bool direct_patchwise_active(void) {
    return direct_build_mode && getenv("GOOSE_NATIVE_DIRECT_PATCHWISE") != NULL;
}

static bool direct_patchwise_table(int table) {
    if (!direct_patchwise_active()) return false;
    switch (table) {
    case T_P_builtin_symbols:
    case T_C_scopes: case T_C_variables: case T_C_variable_lookup:
    case T_C_environments: case T_C_environment_heads:
    case T_C_syntax_nodes: case T_C_syntax_lookup: case T_C_reparse_body_tok:
    case T_C_node_nonnegative: case T_C_backedges: case T_C_render_hooks:
    case T_C_need_frames: case T_C_need_edges: case T_C_roots:
        return true;
    default:
        return false;
    }
}

static void direct_drop_patches(int table) {
    DirectPatchTable *patch = &direct_patches[table];
    free(patch->suffix.data);
    free(patch->ids);
    free(patch->data);
    *patch = (DirectPatchTable){0};
}

static bool direct_begin_patches(int table, OwnerRows prior, int64_t end, size_t width) {
    if (!width || end < prior.len || (uint64_t)(end - prior.len) > (SIZE_MAX - 1) / width ||
        (prior.len && prior.width != (int64_t)width)) return false;
    DirectPatchTable *patch = &direct_patches[table];
    SPARSE_REQUIRE(!patch->suffix.data);
    uint8_t *data = malloc((size_t)(end - prior.len) * width + 1);
    SPARSE_REQUIRE(data);
    patch->suffix = (BuildRows){data, prior.len, end, width};
    patch->prior = prior;
    return true;
}

static uint8_t *direct_patch_prefix(int table, int64_t id, size_t width) {
    DirectPatchTable *patch = &direct_patches[table];
    if (width != patch->suffix.width || id < 0 || id >= patch->prior.len || id > UINT32_MAX)
        return NULL;
    if (patch->count && patch->ids[patch->count - 1] == (uint32_t)id)
        return patch->data + (patch->count - 1) * width;
    if (patch->count && patch->ids[patch->count - 1] > (uint32_t)id) return NULL;
    if (patch->count == patch->capacity) {
        size_t next = patch->capacity ? patch->capacity * 2 : 64;
        if (next < patch->capacity || next > SIZE_MAX / width || next > SIZE_MAX / sizeof *patch->ids)
            return NULL;
        patch->ids = realloc(patch->ids, next * sizeof *patch->ids);
        patch->data = realloc(patch->data, next * width);
        SPARSE_REQUIRE(patch->ids && patch->data);
        patch->capacity = next;
    }
    uint8_t *out = patch->data + patch->count * width;
    memcpy(out, owner_row(patch->prior, id, (int64_t)width), width);
    patch->ids[patch->count++] = (uint32_t)id;
    return out;
}

static size_t direct_publish_patches(GRef p, GRef c, int table) {
    const DirectPatchTable *patch = &direct_patches[table];
    const BuildRows *suffix = &patch->suffix;
    const size_t width = suffix->width;
    if (suffix->end > suffix->first) {
        GRef ref = delta_ref(g_address(p), g_address(c), table);
        g_reserve(ref, 3, -1, 0, width, suffix->end);
        g_set_len(ref, 3, -1, 0, suffix->end);
    }
    uint8_t *out = (uint8_t *)owner_table(p, c, table).data;
    for (size_t i = 0; i < patch->count; ++i)
        memcpy(out + (size_t)patch->ids[i] * width, patch->data + i * width, width);
    const size_t tail = (size_t)(suffix->end - suffix->first) * width;
    if (tail) memcpy(out + (size_t)suffix->first * width, suffix->data, tail);
    return tail + patch->count * width;
}

static void direct_check_patches(GRef p, GRef c, const OwnerRows *before) {
    for (int table = 0; table < DELTA_TABLES; ++table) {
        const DirectPatchTable *view = &direct_patches[table];
        const BuildRows *suffix = &view->suffix;
        if (!suffix->data) continue;
        const OwnerRows ordered = owner_table(p, c, table);
        int64_t end = ordered.len < suffix->end ? ordered.len : suffix->end;
        SPARSE_REQUIRE(!end || ordered.width == (int64_t)suffix->width);
        size_t at = 0, different = 0;
        for (int64_t i = 0; i < end; ++i) {
            const uint8_t *expected;
            if (i >= suffix->first) expected = build_append_row(suffix, i);
            else if (at < view->count && view->ids[at] == (uint32_t)i)
                expected = view->data + at++ * suffix->width;
            else expected = owner_row(before[table], i, (int64_t)suffix->width);
            if (memcmp(expected, owner_row(ordered, i, (int64_t)suffix->width), suffix->width)) {
                if (++different <= 2)
                    fprintf(stderr, "LIVE_DIRECT_PATCH_DIFFERENT %d %" PRId64 "\n", table, i);
            }
        }
        fprintf(stderr, "LIVE_DIRECT_PATCH_COMPARE %d %" PRId64 " %" PRId64 " %zu %zu\n",
                table, suffix->end, ordered.len, view->count, different);
    }
}
