static bool direct_patch_extra_index(DeltaProgram *p) {
    const StateRows extras = state_view(T_P_node_extras);
    const OwnerRows before = state.before[T_P_node_extras];
    const OwnerRows prior = state.before[T_P_node_extra_direct];
    const int table = T_P_node_extra_direct;
    if (extras.len < before.len || prior.width != 4) return false;
    for (int64_t i = 0; i < before.len; ++i)
        if (cell32(extras.data + (size_t)i * 32, 0) != cell32(owner_row(before, i, 32), 0))
            return false;
    const size_t added = (size_t)(extras.len - before.len);
    BuildListLink *updates = malloc((added + 1) * sizeof *updates);
    SPARSE_REQUIRE(updates);
    int64_t end = prior.len, neg = p->P_node_extra_neg;
    size_t count = 0;
    for (int64_t i = before.len; i < extras.len; ++i) {
        const int64_t key = cell32(extras.data + (size_t)i * 32, 0);
        if (key < 0) {
            ++neg;
            continue;
        }
        if (key >= end) end = key + 1;
        updates[count++] = (BuildListLink){key, i};
    }
    qsort(updates, count, sizeof *updates, compare_list_link);
    if (!direct_begin_patches(table, prior, end, 4)) {
        free(updates);
        return false;
    }
    DirectPatchTable *view = &direct_patches[table];
    memset(view->suffix.data, 0, (size_t)(end - prior.len) * 4);
    for (size_t i = 0; i < count; ++i) {
        const int64_t key = updates[i].function;
        uint8_t *into = key < prior.len ? direct_patch_prefix(table, key, 4) :
                        view->suffix.data + (size_t)(key - prior.len) * 4;
        SPARSE_REQUIRE(into && !cell32(into, 0));
        state_put32(into, 0, updates[i].row + 1);
    }
    free(updates);

    int64_t cap = state.before[T_P_node_extra_slots].len;
    SPARSE_REQUIRE(cap > 0);
    while (cap <= (neg - 1) * 2) cap *= 2;
    StateRows hashed = state_size(T_P_node_extra_slots, 4, cap);
    memset(hashed.data, 0, (size_t)cap * 4);
    for (int64_t i = 0; i < extras.len; ++i) {
        const int64_t key = cell32(extras.data + (size_t)i * 32, 0);
        if (key >= 0) continue;
        uint64_t hash = (uint64_t)key * UINT64_C(11400714819323198485);
        size_t slot = (hash ^ (hash >> 32)) & (uint64_t)(cap - 1);
        while (cell32(hashed.data, slot * 4)) slot = (slot + 1) & (size_t)(cap - 1);
        state_put32(hashed.data, slot * 4, i + 1);
    }
    p->P_node_extra_neg = neg;
    fprintf(stderr, "LIVE_DIRECT_EXTRA_INDEX_PATCHES %zu %" PRId64 "\n", view->count, end - prior.len);
    return true;
}
