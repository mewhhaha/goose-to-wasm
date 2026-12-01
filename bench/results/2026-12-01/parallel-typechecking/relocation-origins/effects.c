static bool find_receipt_rows(const SummaryReceipt *receipt, const BuildRows *worker,
                              OwnerRows lists, OwnerRows prior, const BuildAllocationMap *map,
                              const int64_t *inverse, int64_t *targets) {
    const bool effect = receipt->domain == O_EFFECTS;
    const size_t width = effect ? 32 : 40, root_field = effect ? 8 : 16;
    const int64_t function = known_build_id(O_NODES, receipt->function);
    if (function < 0 || function >= lists.len || receipt->first < map->cut ||
        receipt->reusable < 0 || receipt->count <= receipt->reusable ||
        receipt->count - receipt->reusable > map->end - receipt->first) return false;

    const uint8_t *list = owner_row(lists, function, 20);
    const int64_t initial = cell64(list, 0), final = cell64(list, 8);
    if (effect && receipt->count != cell32(list, 16)) return false;
    int64_t at = initial, last = -1;
    for (int64_t i = 0; i < receipt->count; ++i) {
        if (at < 0 || at >= map->prior || at >= prior.len || at <= last) return false;
        const uint8_t *canonical = owner_row(prior, at, width);
        if (cell64(canonical, 0) != function) return false;
        if (i >= receipt->reusable) {
            const int64_t local = receipt->first + i - receipt->reusable;
            const uint8_t *row = build_append_row(worker, local);
            if (!row || cell64(row, 0) != receipt->function) return false;
            const int64_t raw_symbol = cell64(row, root_field);
            const int64_t symbol = known_build_id(O_SYMBOLS, raw_symbol);
            if ((raw_symbol >= 0 && symbol < 0) || symbol != cell64(canonical, root_field) ||
                cell64(row, root_field + 8) != cell64(canonical, root_field + 8) ||
                (!effect && cell64(row, 8) != cell64(canonical, 8))) return false;
            const int64_t proposed = map->forward[local - map->cut];
            if (map->blocked[local - map->cut] || (proposed >= 0 && proposed != at) ||
                (inverse[at] != -1 && inverse[at] != local)) return false;
            targets[i - receipt->reusable] = at;
        }
        last = at;
        at = cell64(canonical, width - 8);
    }
    return at < 0 && last == final;
}

static void alias_summary_receipts(GRef p, GRef c, int domain) {
    BuildAllocationMap *map = &planned_ids[domain];
    if (!map->forward || !build_meta->summary_receipt_count) return;
    const bool effect = domain == O_EFFECTS;
    const char *role = effect ? "EFFECT" : "RETURN";
    const int table = effect ? T_C_effects : T_C_return_roots;
    const OwnerRows lists = owner_table(p, c, effect ? T_C_effect_lists : T_C_return_root_lists);
    const OwnerRows prior = owner_table(p, c, table);
    BuildRows worker = {0};
    if (!read_build_appends(table, map->cut, map->end, effect ? 32 : 40, &worker)) return;
    int64_t *inverse = malloc(((size_t)map->prior + 1) * sizeof *inverse);
    SPARSE_REQUIRE(inverse);
    memset(inverse, 0xff, (size_t)map->prior * sizeof *inverse);
    for (int64_t i = map->cut; i < map->end; ++i) {
        const int64_t slot = map->forward[i - map->cut];
        if (slot >= 0 && slot < map->prior) inverse[slot] = inverse[slot] == -1 ? i : -2;
    }
    for (size_t i = 0; i < build_meta->summary_receipt_count; ++i) {
        const SummaryReceipt *receipt = &build_meta->summary_receipts[i];
        if (receipt->domain != domain) continue;
        const int64_t count = receipt->count - receipt->reusable;
        int64_t targets[PEER_MAX / PEER_EFFECT_HEADER];
        if (count <= 0 || count > (int64_t)DELTA_COUNT(targets) ||
            !find_receipt_rows(receipt, &worker, lists, prior, map, inverse, targets)) {
            fprintf(stderr, "LIVE_%s_ALIAS_REJECT %" PRId64 " %" PRId64 "\n",
                    role, receipt->function, count);
            continue;
        }
        for (int64_t k = 0; k < count; ++k) {
            map->forward[receipt->first + k - map->cut] = targets[k];
            inverse[targets[k]] = receipt->first + k;
        }
        fprintf(stderr, "LIVE_%s_ALIAS %" PRId64 " %" PRId64 " %" PRId64 "\n",
                role, receipt->function, count, targets[0]);
    }
    free(inverse);
    free(worker.data);
}
