static bool direct_stage_list_patches(GRef p, GRef c, const BuildListProjection *list) {
    const OwnerRows prior = owner_table(p, c, list->index);
    if (list->first != prior.len || !direct_begin_patches(list->index, prior, list->end, 20))
        return false;
    DirectPatchTable *view = &direct_patches[list->index];
    for (int64_t i = list->first; i < list->end; ++i)
        memcpy(view->suffix.data + (size_t)(i - list->first) * 20, empty_build_list, 20);
    for (size_t i = 0; i < list->count; ++i) {
        const int64_t function = list->patches[i].function;
        if (function < 0 || function >= list->end) goto reject;
        uint8_t *into = function < list->first ? direct_patch_prefix(list->index, function, 20) :
            view->suffix.data + (size_t)(function - list->first) * 20;
        if (!into) goto reject;
        memcpy(into, list->patches[i].row, 20);
    }
    const StateRows values = direct_rows[list->table];
    memcpy(values.data, list->base_rows, (size_t)list->rows * (size_t)values.width);
    return true;
reject:
    direct_drop_patches(list->index);
    return false;
}

/* Effect keys */
static const uint8_t *direct_patch_view_row(int table, int64_t id) {
    const DirectPatchTable *view = &direct_patches[table];
    if (id >= view->suffix.first) return build_append_row(&view->suffix, id);
    size_t first = 0, last = view->count;
    while (first < last) {
        size_t mid = first + (last - first) / 2;
        if (view->ids[mid] < id) first = mid + 1;
        else last = mid;
    }
    if (first < view->count && view->ids[first] == id)
        return view->data + first * view->suffix.width;
    return owner_row(view->prior, id, (int64_t)view->suffix.width);
}

/* Find list owners by scanning the smaller effect array. Walk each owner's
   live list once so detached effect records cannot enter the lookup. */
static void direct_patch_effect_index(DeltaChecker *c) {
    const int64_t functions = direct_patches[T_C_effect_lists].suffix.end;
    const StateRows effects = state_view(T_C_effects);
    const int64_t nodes = state_segment_row ? state_segment_nodes : state_view(T_P_nodes).len;
    SPARSE_REQUIRE(functions <= nodes);
    uint8_t *seen = calloc((size_t)functions + 1, 1);
    uint64_t *keys = malloc(((size_t)effects.len + 1) * sizeof *keys);
    SPARSE_REQUIRE(seen && keys);
    int64_t count = 0;
    for (int64_t row = 0; row < effects.len; ++row) {
        const int64_t function = cell64(effects.data + (size_t)row * 32, 0);
        if (function < 0 || function >= functions || seen[function]) continue;
        seen[function] = 1;
        const uint8_t *head = direct_patch_view_row(T_C_effect_lists, function);
        if (cell32(head, 16) <= 16 || (cell64(state_row(T_P_nodes, function, 64), 8) & 256)) continue;
        for (int64_t id = cell64(head, 0); id >= 0;) {
            SPARSE_REQUIRE(id < effects.len && count < effects.len);
            const uint8_t *effect = effects.data + (size_t)id * 32;
            keys[count++] = ((uint64_t)function << 34) | ((uint64_t)cell64(effect, 8) << 4) |
                            (uint64_t)(cell64(effect, 16) + 1);
            id = cell64(effect, 24);
        }
    }
    free(seen);
    qsort(keys, (size_t)count, sizeof *keys, state_u64_compare);
    int64_t used = 0;
    for (int64_t i = 0; i < count; ++i)
        if (!i || keys[i] != keys[i - 1]) keys[used++] = keys[i];
    int64_t cap = state.before[T_C_effect_table].len;
    SPARSE_REQUIRE(cap > 0);
    while (cap <= 2 * (used + 1)) cap *= 2;
    StateRows out = state_size(T_C_effect_table, 8, cap);
    memset(out.data, 0, (size_t)cap * 8);
    for (int64_t i = 0; i < used; ++i) {
        uint64_t key = keys[i], hash = key * UINT64_C(11400714819323198485);
        size_t slot = (hash ^ (hash >> 31)) & (uint64_t)(cap - 1);
        while (cell64(out.data, slot * 8)) slot = (slot + 1) & (uint64_t)(cap - 1);
        live_set_word(out.data, slot * 8, (int64_t)key);
    }
    c->C_effect_table_used = used;
    free(keys);
}
