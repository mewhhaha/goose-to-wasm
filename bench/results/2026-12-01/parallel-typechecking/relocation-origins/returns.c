static bool find_receipt_return_rows(const ReturnReceipt *receipt, const BuildRows *worker,
                                     OwnerRows lists, OwnerRows prior, const BuildAllocationMap *map,
                                     int64_t *targets) {
    const int64_t function = known_build_id(O_NODES, receipt->function);
    if (function < 0 || function >= lists.len || receipt->first < map->cut ||
        receipt->reusable < 0 || receipt->count <= receipt->reusable ||
        receipt->count - receipt->reusable > map->end - receipt->first) return false;

    const uint8_t *list = owner_row(lists, function, 20);
    const int64_t initial = cell64(list, 0), final = cell64(list, 8);
    int64_t at = initial, last = -1;
    for (int64_t i = 0; i < receipt->count; ++i) {
        if (at < 0 || at >= map->prior || at >= prior.len || at <= last) return false;
        const uint8_t *canonical = owner_row(prior, at, 40);
        if (cell64(canonical, 0) != function) return false;
        if (i >= receipt->reusable) {
            const int64_t local = receipt->first + i - receipt->reusable;
            const uint8_t *row = build_append_row(worker, local);
            if (!row || cell64(row, 0) != receipt->function) return false;
            const int64_t raw_symbol = cell64(row, 16);
            const int64_t symbol = known_build_id(O_SYMBOLS, raw_symbol);
            if ((raw_symbol >= 0 && symbol < 0) || cell64(row, 8) != cell64(canonical, 8) ||
                symbol != cell64(canonical, 16) || cell64(row, 24) != cell64(canonical, 24))
                return false;
            const int64_t proposed = map->forward[local - map->cut];
            if (map->blocked[local - map->cut] || (proposed >= 0 && proposed != at)) return false;
            for (int64_t old = map->cut; old < map->end; ++old)
                if (old != local && map->forward[old - map->cut] == at) return false;
            targets[i - receipt->reusable] = at;
        }
        last = at;
        at = cell64(canonical, 32);
    }
    return at < 0 && last == final;
}

static void alias_return_receipts(GRef p, GRef c) {
    BuildAllocationMap *map = &planned_ids[O_RETURNS];
    if (!map->forward || !build_meta->return_receipt_count) return;
    const OwnerRows lists = owner_table(p, c, T_C_return_root_lists);
    const OwnerRows prior = owner_table(p, c, T_C_return_roots);
    BuildRows worker = {0};
    if (!read_build_appends(T_C_return_roots, map->cut, map->end, 40, &worker)) return;
    for (size_t i = 0; i < build_meta->return_receipt_count; ++i) {
        const ReturnReceipt *receipt = &build_meta->return_receipts[i];
        const int64_t count = receipt->count - receipt->reusable;
        int64_t targets[PEER_MAX / PEER_RETURN_WORDS];
        if (count <= 0 || count > (int64_t)DELTA_COUNT(targets) ||
            !find_receipt_return_rows(receipt, &worker, lists, prior, map, targets)) {
            fprintf(stderr, "LIVE_RETURN_ALIAS_REJECT %" PRId64 " %" PRId64 "\n",
                    receipt->function, count);
            continue;
        }
        for (int64_t k = 0; k < count; ++k)
            map->forward[receipt->first + k - map->cut] = targets[k];
        fprintf(stderr, "LIVE_RETURN_ALIAS %" PRId64 " %" PRId64 " %" PRId64 "\n",
                receipt->function, count, targets[0]);
    }
    free(worker.data);
}
