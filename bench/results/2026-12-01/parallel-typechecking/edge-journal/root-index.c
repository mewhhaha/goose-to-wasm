static BuildRows projected_root_indexes[2];

static bool stage_root_index_change(BuildRows *out, int domain, int64_t capacity, int64_t bias,
                                    int64_t index, int32_t before, int32_t after) {
    const BuildAllocationMap *axis = &planned_ids[domain];
    const int64_t local_owner = index - bias;
    const int64_t owner = local_owner >= 0 ? known_build_id(domain, local_owner) : local_owner;
    const int64_t canonical = owner + bias;
    if ((local_owner >= 0 && owner < 0) || canonical < 0 || canonical >= capacity) return false;
    if (local_owner >= axis->cut && owner < axis->prior) return true;
    const int64_t new_head = known_build_id(O_ROOTS, after);
    const int64_t old_head = build_prefix_id(O_ROOTS, before);
    if ((after >= 0 && new_head < 0) || (before >= 0 && old_head < 0)) return false;
    uint8_t *slot = out->data + (size_t)canonical * 4;
    const int64_t prior = cell32(slot, 0);
    if (prior != old_head && prior != new_head) {
        fprintf(stderr, "LIVE_DIRECT_ROOT_INDEX_CONFLICT %d %" PRId64 " %" PRId64
                " %" PRId64 " %" PRId64 "\n", domain, canonical, prior, old_head, new_head);
        return false;
    }
    state_put32(slot, 0, new_head);
    if (canonical >= out->end) out->end = canonical + 1;
    return true;
}

static bool stage_build_root_index(GRef p, GRef c, bool symbols, BuildRows *out) {
    const int table = symbols ? T_C_root_symbols : T_C_root_nodes;
    const int domain = symbols ? O_SYMBOLS : O_NODES;
    const int64_t bias = symbols ? 9 : 0;
    const int64_t capacity = planned_ids[domain].final + bias;
    const OwnerRows prior = owner_table(p, c, table);
    if (capacity < prior.len || capacity < 0 || (uint64_t)capacity >= SIZE_MAX / 4) return false;
    const int64_t first = build_meta->cut[table], end = build_meta->worker_root_index_ends[symbols];
    BuildRows worker = {0};
    if (!read_build_appends(table, first, end, 4, &worker)) return false;
    uint8_t *data = malloc((size_t)capacity * 4 + 1);
    SPARSE_REQUIRE(data);
    if (prior.len) memcpy(data, prior.data, (size_t)prior.len * 4);
    memset(data + (size_t)prior.len * 4, 255, (size_t)(capacity - prior.len) * 4);
    BuildRows staged = {data, 0, prior.len, 4};
    size_t patches = 0, appends = 0;
    for (size_t i = 0; i < build_meta->root_index_changes; ++i) {
        const RootIndexChange *patch = &build_meta->root_index_patch[i];
        if (patch->table != table) continue;
        if (patch->index < 0 || patch->index >= first ||
            !stage_root_index_change(&staged, domain, capacity, bias, patch->index, patch->before, patch->after))
            goto reject;
        ++patches;
    }
    for (int64_t i = first; i < end; ++i) {
        const int32_t head = cell32(build_append_row(&worker, i), 0);
        if (head < 0) continue;
        if (!stage_root_index_change(&staged, domain, capacity, bias, i, -1, head)) goto reject;
        ++appends;
    }
    free(worker.data);
    *out = staged;
    fprintf(stderr, "LIVE_DIRECT_ROOT_INDEX_STAGE %d %zu %zu %" PRId64 "\n",
            table, patches, appends, staged.end);
    return true;
reject:
    fprintf(stderr, "LIVE_DIRECT_ROOT_INDEX_REJECT %d %zu %zu\n", table, patches, appends);
    free(worker.data);
    free(data);
    return false;
}

static void stage_build_root_indexes(GRef p, GRef c) {
    if (!direct_build_mode || !build_meta->root_index_audit || build_meta->root_index_overflow) return;
    stage_build_root_index(p, c, false, &projected_root_indexes[0]);
    stage_build_root_index(p, c, true, &projected_root_indexes[1]);
}

static void audit_build_root_indexes(GRef p, GRef c) {
    for (int i = 0; i < 2; ++i) {
        const int table = i ? T_C_root_symbols : T_C_root_nodes;
        BuildRows *projected = &projected_root_indexes[i];
        if (!projected->data) continue;
        const OwnerRows actual = owner_table(p, c, table);
        size_t differing = 0;
        for (int64_t j = 0; j < projected->end && j < actual.len; ++j)
            differing += cell32(build_append_row(projected, j), 0) != cell32(owner_row(actual, j, 4), 0);
        fprintf(stderr, "LIVE_DIRECT_ROOT_INDEX_COMPARE %d %" PRId64 " %" PRId64 " %zu\n",
                table, projected->end, actual.len, differing);
        free(projected->data);
        *projected = (BuildRows){0};
    }
}
