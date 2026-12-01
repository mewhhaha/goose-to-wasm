static int64_t matching_prior_edge(OwnerRows prior, const BuildAllocationMap *map,
                                    const int64_t *key) {
    int64_t found = -1;
    for (int64_t i = map->cut; i < map->prior; ++i) {
        const uint8_t *row = owner_row(prior, i, 24);
        if (memcmp(row, key, 24)) continue;
        if (found >= 0) return -1;
        found = i;
    }
    return found;
}

static void alias_need_edges(GRef p, GRef c) {
    BuildAllocationMap *map = &planned_ids[O_EDGES];
    const BuildAllocationMap *frames = &planned_ids[O_FRAMES];
    if (!map->forward || !frames->forward) return;
    const OwnerRows prior = owner_table(p, c, T_C_need_edges);
    BuildRows worker = {0};
    if (prior.len != map->prior || !read_build_appends(T_C_need_edges, map->cut, map->end, 24, &worker))
        return;

    bool *used = calloc((size_t)map->prior + 1, sizeof *used);
    SPARSE_REQUIRE(used);
    for (int64_t i = map->cut; i < map->end; ++i) {
        const int64_t mapped = map->forward[i - map->cut];
        if (mapped >= 0) used[mapped] = true;
    }
    size_t eligible = 0, paired = 0;
    for (int64_t i = map->cut; i < map->end; ++i) {
        int64_t *mapped = &map->forward[i - map->cut];
        if (*mapped >= 0 || map->blocked[i - map->cut]) continue;
        const uint8_t *row = build_append_row(&worker, i);
        const int64_t path = cell64(row, 16);
        if (path < frames->cut || path >= frames->end) continue;
        const int64_t canonical_path = frames->forward[path - frames->cut];
        if (canonical_path < frames->cut || canonical_path >= frames->prior) continue;
        const int64_t raw_function = cell64(row, 0), raw_token = cell64(row, 8);
        const int64_t function = known_build_id(O_NODES, raw_function);
        const int64_t token = known_build_id(O_TOKENS, raw_token);
        if (function < 0 || (raw_token >= 0 && token < 0)) continue;
        ++eligible;
        const int64_t key[] = {function, token, canonical_path};
        const int64_t prior_edge = matching_prior_edge(prior, map, key);
        if (prior_edge < 0 || used[prior_edge]) continue;
        *mapped = prior_edge;
        used[prior_edge] = true;
        ++paired;
    }
    fprintf(stderr, "LIVE_NEED_EDGE_ALIAS %zu %zu\n", eligible, paired);
    free(used);
    free(worker.data);
}
