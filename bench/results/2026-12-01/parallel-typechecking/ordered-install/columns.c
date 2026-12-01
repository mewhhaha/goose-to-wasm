static bool direct_stage_columns(GRef p, GRef c) {
    const int table = T_P_token_columns;
    DeltaTable info;
    size_t at;
    if (!direct_packet_table(table, &info, &at)) return false;
    const int64_t cut = build_meta->cut[table];
    if (info.count == cut && !info.ranges) return true;
    if (info.width != 8 || info.count < cut) return false;
    if (info.ranges) {
        DeltaRange first;
        if (build_packet->size - at < sizeof first) return false;
        memcpy(&first, (const uint8_t *)build_packet + at, sizeof first);
        if (first.offset < (uint64_t)cut * 8) return false;
    }
    BuildRows worker = {0};
    if (!read_build_appends(table, cut, info.count, 8, &worker)) return false;
    const int64_t prior = owner_table(p, c, table).len;
    StateRows rows = direct_copy_table(p, c, table, 8, prior + info.count - cut);
    if (!rows.data) {
        free(worker.data);
        return false;
    }
    int64_t out = prior;
    int64_t last = prior ? cell32(rows.data + (size_t)(prior - 1) * 8, 0) : -1;
    for (int64_t i = cut; i < info.count; ++i) {
        const uint8_t *row = build_append_row(&worker, i);
        const int64_t token = known_build_id(O_TOKENS, cell32(row, 0));
        if (token >= 0 && token < planned_ids[O_TOKENS].prior) continue;
        if (token <= last || token > INT32_MAX) {
            free(worker.data);
            free(rows.data);
            return false;
        }
        uint8_t *into = rows.data + (size_t)out++ * 8;
        state_put32(into, 0, token);
        memcpy(into + 4, row + 4, 4);
        last = token;
    }
    free(worker.data);
    rows.len = out;
    direct_rows[table] = rows;
    return true;
}

static size_t active_effect_keys(OwnerRows effect_table, OwnerRows nodes, uint64_t *keys) {
    size_t count = 0;
    for (int64_t i = 0; i < effect_table.len; ++i) {
        const uint64_t key = (uint64_t)cell64(owner_row(effect_table, i, 8), 0);
        if (!key || key == 15) continue;
        const int64_t function = (int64_t)(key >> 34);
        SPARSE_REQUIRE(function < nodes.len);
        if (!(cell64(owner_row(nodes, function, 64), 8) & 256)) keys[count++] = key;
    }
    qsort(keys, count, sizeof *keys, state_u64_compare);
    return count;
}

static void compare_direct_effect_keys(GRef p, GRef c, StateRows projected, OwnerRows ordered) {
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    uint64_t *left = malloc(((size_t)projected.len + 1) * sizeof *left);
    uint64_t *right = malloc(((size_t)ordered.len + 1) * sizeof *right);
    SPARSE_REQUIRE(left && right);
    const size_t a = active_effect_keys((OwnerRows){projected.data, projected.len, projected.width}, nodes, left);
    const size_t b = active_effect_keys(ordered, nodes, right);
    fprintf(stderr, "LIVE_DIRECT_EFFECT_KEYS %zu %zu %d\n", a, b,
            a == b && !memcmp(left, right, a * sizeof *left));
    free(left);
    free(right);
}
