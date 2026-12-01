typedef struct { int64_t function, row; } BuildListLink;
typedef struct { int64_t function; uint8_t row[20]; } BuildListPatch;
typedef struct {
    int index, table;
    int64_t first, end, rows;
    BuildListPatch *patches;
    size_t count;
    uint8_t *base_lists, *base_rows;
} BuildListProjection;

static BuildListProjection projected_lists[2];

static const uint8_t empty_build_list[20] = {
    255, 255, 255, 255, 255, 255, 255, 255,
    255, 255, 255, 255, 255, 255, 255, 255,
};

static int compare_list_link(const void *x, const void *y) {
    const BuildListLink *a = x, *b = y;
    return a->function == b->function ? cmp_i64(a->row, b->row) : cmp_i64(a->function, b->function);
}

static bool stage_build_list(GRef p, GRef c, bool effects, const BuildRows *append,
                             BuildListProjection *out) {
    const int index = effects ? T_C_effect_lists : T_C_return_root_lists;
    const int table = effects ? T_C_effects : T_C_return_roots;
    const size_t width = effects ? 32 : 40;
    const OwnerRows lists = owner_table(p, c, index), prior = owner_table(p, c, table);
    if (!append->data || append->first != prior.len || append->width != width) return false;
    const size_t added = (size_t)(append->end - append->first);
    BuildListLink *links = malloc((added + 1) * sizeof *links);
    BuildListPatch *patches = malloc((added + 1) * sizeof *patches);
    uint8_t *old_lists = malloc((size_t)lists.len * 20 + 1);
    uint8_t *old_rows = malloc((size_t)prior.len * width + 1);
    SPARSE_REQUIRE(links && patches && old_lists && old_rows);
    if (lists.len) memcpy(old_lists, lists.data, (size_t)lists.len * 20);
    if (prior.len) memcpy(old_rows, prior.data, (size_t)prior.len * width);
    size_t used = 0, written = 0, prefix = 0;
    int64_t end = lists.len;
    for (int64_t i = append->first; i < append->end; ++i) {
        const uint8_t *row = build_append_row(append, i);
        const int64_t function = cell64(row, 0);
        if (function < 0 && !effects && cell64(row, width - 8) == -1) continue;
        if (function < 0 || function >= planned_ids[O_NODES].final) goto reject;
        links[used++] = (BuildListLink){function, i};
        if (function >= end) end = function + 1;
    }
    qsort(links, used, sizeof *links, compare_list_link);
    for (size_t i = 0; i < used;) {
        const int64_t function = links[i].function;
        size_t after = i + 1;
        while (after < used && links[after].function == function) ++after;
        for (size_t j = i; j < after; ++j) {
            const uint8_t *row = build_append_row(append, links[j].row);
            const int64_t expected = j + 1 < after ? links[j + 1].row : -1;
            if (cell64(row, width - 8) != expected) goto reject;
        }
        BuildListPatch *patch = &patches[written++];
        patch->function = function;
        const uint8_t *from = function < lists.len ? owner_row(lists, function, 20) : empty_build_list;
        memcpy(patch->row, from, sizeof patch->row);
        const int64_t head = cell64(from, 0), tail = cell64(from, 8);
        if ((head < 0) != (tail < 0)) goto reject;
        if (tail >= 0) {
            if (tail >= prior.len || head > tail) goto reject;
            uint8_t *previous = old_rows + (size_t)tail * width;
            if (cell64(previous, 0) != function || cell64(previous, width - 8) != -1) goto reject;
            live_set_word(previous, width - 8, links[i].row);
            ++prefix;
        } else live_set_word(patch->row, 0, links[i].row);
        live_set_word(patch->row, 8, links[after - 1].row);
        if (effects) state_put32(patch->row, 16, (int64_t)cell32(from, 16) + (int64_t)(after - i));
        i = after;
    }
    free(links);
    *out = (BuildListProjection){index, table, lists.len, end, prior.len, patches, written, old_lists, old_rows};
    fprintf(stderr, "LIVE_DIRECT_LIST_STAGE %d %zu %zu %" PRId64 " %" PRId64 "\n",
            index, written, prefix, lists.len, end);
    return true;
reject:
    free(links);
    free(patches);
    free(old_lists);
    free(old_rows);
    fprintf(stderr, "LIVE_DIRECT_LIST_REJECT %d %zu\n", index, written);
    return false;
}

static void stage_build_lists(GRef p, GRef c) {
    if (!direct_build_mode || !getenv("GOOSE_NATIVE_DIRECT_LIST_AUDIT")) return;
    const uint64_t start = delta_ns();
    for (size_t i = 0; i < DELTA_COUNT(plain_projection); ++i) {
        const int domain = plain_projection[i].domain;
        if (domain == O_EFFECTS)
            stage_build_list(p, c, true, &plain_staged[i], &projected_lists[0]);
        else if (domain == O_RETURNS)
            stage_build_list(p, c, false, &plain_staged[i], &projected_lists[1]);
    }
    fprintf(stderr, "LIVE_DIRECT_LIST_TIME %" PRIu64 "\n", delta_ns() - start);
}

static void audit_build_lists(GRef p, GRef c) {
    for (size_t n = 0; n < DELTA_COUNT(projected_lists); ++n) {
        BuildListProjection *list = &projected_lists[n];
        if (!list->patches) continue;
        const OwnerRows index = owner_table(p, c, list->index);
        const OwnerRows rows = owner_table(p, c, list->table);
        size_t patch = 0, diff = 0, row_diff = 0;
        for (int64_t i = 0; i < list->end && i < index.len; ++i) {
            const uint8_t *expected = i < list->first ? list->base_lists + (size_t)i * 20 : empty_build_list;
            if (patch < list->count && list->patches[patch].function == i)
                expected = list->patches[patch++].row;
            diff += memcmp(expected, owner_row(index, i, 20), 20) != 0;
        }
        const size_t width = list->table == T_C_effects ? 32 : 40;
        for (int64_t i = 0; i < list->rows && i < rows.len; ++i)
            row_diff += memcmp(list->base_rows + (size_t)i * width, owner_row(rows, i, width), width) != 0;
        fprintf(stderr, "LIVE_DIRECT_LIST_COMPARE %d %" PRId64 " %" PRId64 " %zu %zu\n",
                list->index, list->end, index.len, diff, row_diff);
        free(list->patches);
        free(list->base_lists);
        free(list->base_rows);
        *list = (BuildListProjection){0};
    }
}
