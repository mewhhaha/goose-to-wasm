static int64_t ordered_root_value(int64_t local) {
    if (local >= 0) {
        const int64_t mapped = known_build_id(O_NODES, local);
        return mapped >= 0 ? mapped : INT64_MIN;
    }
    if (local <= -10) {
        const int64_t mapped = known_build_id(O_SYMBOLS, -10 - local);
        return mapped >= 0 ? -10 - mapped : INT64_MIN;
    }
    return local;
}

static uint8_t *root_action_head(BuildRows *indexes, const int64_t *sizes, int64_t value, bool write) {
    if (value == INT64_MIN) return NULL;
    const bool symbol = value < 0;
    const int64_t index = symbol ? -1 - value : value;
    if (index >= sizes[symbol]) return NULL;
    if (write && index >= indexes[symbol].end) indexes[symbol].end = index + 1;
    return indexes[symbol].data + (size_t)index * 4;
}

static bool append_ordered_root(const OwnerRows *prior, BuildRows *appends, int64_t id,
                                int64_t dest, int32_t head, size_t *relinked) {
    const uint8_t *at = build_append_row(appends, id);
    if (!at || cell32(at, 0) != dest) return false;
    const int32_t root = cell32(at, 4), kind = cell32(at, 8);
    int64_t next = head;
    while (next >= 0) {
        if (next >= id) return false;
        const uint8_t *previous = next < prior->len ? owner_row(*prior, next, 16) :
                                   build_append_row(appends, next);
        if (!previous || (cell32(previous, 4) == root && cell32(previous, 8) == kind)) return false;
        const int32_t link = cell32(previous, 12);
        if (link >= next) return false;
        next = link;
    }
    *relinked += cell32(at, 12) != head;
    state_put32((uint8_t *)at, 12, head);
    return true;
}

static bool stage_root_actions(GRef p, GRef c) {
    if (!direct_build_mode || !build_meta->root_action_record || build_meta->root_action_overflow)
        return false;
    BuildRows *roots = NULL;
    for (size_t i = 0; i < DELTA_COUNT(plain_projection); ++i)
        if (plain_projection[i].domain == O_ROOTS) roots = &plain_staged[i];
    const OwnerRows prior = owner_table(p, c, T_C_roots);
    if (!roots || !roots->data || roots->first != prior.len || roots->width != 16) return false;
    BuildRows indexes[2] = {0}, appends = *roots;
    const int64_t sizes[] = {planned_ids[O_NODES].final, planned_ids[O_SYMBOLS].final + 9};
    for (int i = 0; i < 2; ++i) {
        const OwnerRows base = owner_table(p, c, i ? T_C_root_symbols : T_C_root_nodes);
        if (sizes[i] < base.len || sizes[i] < 0 || (uint64_t)sizes[i] >= SIZE_MAX / 4) goto reject;
        uint8_t *data = malloc((size_t)sizes[i] * 4 + 1);
        SPARSE_REQUIRE(data);
        if (base.len) memcpy(data, base.data, (size_t)base.len * 4);
        memset(data + (size_t)base.len * 4, 255, (size_t)(sizes[i] - base.len) * 4);
        indexes[i] = (BuildRows){data, 0, base.len, 4};
    }
    const size_t bytes = (size_t)(roots->end - roots->first) * 16;
    appends.data = malloc(bytes + 1);
    SPARSE_REQUIRE(appends.data);
    memcpy(appends.data, roots->data, bytes);
    size_t shares = 0, relinked = 0, skipped = 0;
    int64_t next = roots->first;
    for (size_t i = 0; i < build_meta->root_action_count; ++i) {
        const RootAction *action = &build_meta->root_actions[i];
        if (ordered_frame_already_checked(action->frame)) { ++skipped; continue; }
        const int64_t dest = ordered_root_value(action->value);
        uint8_t *cell = root_action_head(indexes, sizes, dest, false);
        if (!cell) goto action_reject;
        int64_t head = -1;
        if (action->append) {
            head = known_build_id(O_ROOTS, action->arg);
            if (head < 0) goto action_reject;
            if (head < roots->first) { ++skipped; continue; }
            if (head != next || !append_ordered_root(&prior, &appends, head, dest,
                                                      cell32(cell, 0), &relinked)) goto action_reject;
            ++next;
        } else {
            const int64_t source = ordered_root_value(action->arg);
            const uint8_t *from = root_action_head(indexes, sizes, source, false);
            if (!from) goto action_reject;
            head = cell32(from, 0);
            if (head < 0 || (cell32(cell, 0) >= 0 && cell32(cell, 0) != head)) goto action_reject;
            ++shares;
        }
        state_put32(root_action_head(indexes, sizes, dest, true), 0, head);
        continue;
action_reject:
        fprintf(stderr, "LIVE_ROOT_ACTION_REJECT %zu %d %" PRId64 " %" PRId64 " %" PRId64 "\n",
                i, action->append, action->value, action->arg, next);
        goto reject;
    }
    if (next != roots->end) {
        fprintf(stderr, "LIVE_ROOT_ACTION_MISSING %" PRId64 " %" PRId64 "\n", next, roots->end);
        goto reject;
    }
    free(roots->data);
    *roots = appends;
    projected_root_indexes[0] = indexes[0];
    projected_root_indexes[1] = indexes[1];
    fprintf(stderr, "LIVE_ROOT_ACTION_REPLAY %zu %zu %zu %zu\n", build_meta->root_action_count,
            skipped, shares, relinked);
    return true;
reject:
    if (appends.data != roots->data) free(appends.data);
    free(indexes[0].data);
    free(indexes[1].data);
    return false;
}
