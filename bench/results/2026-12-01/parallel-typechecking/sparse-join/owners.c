/* Each specialization is appended to its declaration's existing list.
   Group by declaration to produce ordered prefix patches, preserving the
   actual specialization order inside each group. */
static bool direct_patch_spec_owners(StateRows specs, int64_t first) {
    const OwnerRows prior = state.before[T_C_specialization_rows];
    const OwnerRows old_specs = state.before[T_C_specializations];
    if (first < 0 || first > specs.len || first != old_specs.len || prior.width != 16 ||
        (first && memcmp(specs.data, old_specs.data, (size_t)first * 56))) return false;
    const int64_t nodes = state_segment_row ? state_segment_nodes : state_view(T_P_nodes).len;
    const size_t count = (size_t)(specs.len - first);
    BuildListLink *links = malloc((count + 1) * sizeof *links);
    SPARSE_REQUIRE(links);
    int64_t end = prior.len;
    for (size_t i = 0; i < count; ++i) {
        int64_t row = first + (int64_t)i;
        int64_t owner = cell64(specs.data + (size_t)row * 56, 0);
        if (owner < 0 || owner >= nodes) {
            free(links);
            return false;
        }
        if (owner >= end) end = owner + 1;
        links[i] = (BuildListLink){owner, row};
    }
    qsort(links, count, sizeof *links, compare_list_link);
    const int table = T_C_specialization_rows;
    if (!direct_begin_patches(table, prior, end, 16)) {
        free(links);
        return false;
    }
    DirectPatchTable *view = &direct_patches[table];
    memset(view->suffix.data, 255, (size_t)(end - prior.len) * 16);
    for (size_t i = 0; i < count; ++i) {
        const int64_t owner = links[i].function, id = links[i].row;
        uint8_t *index = owner < prior.len ? direct_patch_prefix(table, owner, 16) :
                         view->suffix.data + (size_t)(owner - prior.len) * 16;
        SPARSE_REQUIRE(index);
        const int64_t head = cell64(index, 0), tail = cell64(index, 8);
        SPARSE_REQUIRE((tail < 0) == (head < 0) && tail < id);
        if (tail < 0) live_set_word(index, 0, id);
        else live_set_word(specs.data + (size_t)tail * 56, 40, id);
        live_set_word(specs.data + (size_t)id * 56, 40, -1);
        live_set_word(index, 8, id);
    }
    free(links);
    int64_t cap = state.before[T_C_spec_hash_table].len;
    SPARSE_REQUIRE(cap > 0);
    while (cap <= 2 * specs.len) cap *= 2;
    state_rebuild_spec_hash(specs, cap, 0);
    fprintf(stderr, "LIVE_DIRECT_SPEC_OWNER_PATCHES %zu %" PRId64 "\n", view->count, end - prior.len);
    return true;
}
