static bool ordered_frame_already_checked(int64_t id) {
    const BuildAllocationMap *frames = &planned_ids[O_FRAMES];
    return id >= frames->cut && id < frames->end &&
           frames->forward[id - frames->cut] >= 0 &&
           frames->forward[id - frames->cut] < frames->prior;
}

static bool edge_before_reuse(const uint8_t *row, const OwnedSite *site) {
    return cell64(row, 0) == site->target && cell64(row, 8) == site->token &&
           cell64(row, 16) == site->frame;
}

static bool stage_direct_edges(GRef p, GRef c, BuildRows *out) {
    if (!direct_build_mode || !build_meta->direct_call_record ||
        build_meta->direct_call_overflow || build_meta->worker_needs ||
        build_meta->ordered_needs) return false;
    BuildAllocationMap *map = &planned_ids[O_EDGES];
    const OwnerRows before = owner_table(p, c, T_P_nodes);
    BuildRows worker = {0};
    if (!read_build_appends(T_C_need_edges, map->cut, map->end, 24, &worker)) return false;

    const size_t sites = build_meta->direct_call_count, rows = (size_t)(map->end - map->cut);
    RestoredEdge *insert = malloc((sites + 1) * sizeof *insert);
    int64_t *forward = malloc((rows + 1) * sizeof *forward);
    uint8_t *data = malloc((rows + sites + 1) * 24);
    SPARSE_REQUIRE(insert && forward && data);
    size_t count = 0, removed = 0;
    for (size_t i = 0; i < sites; ++i) {
        const OwnedSite *s = &build_meta->direct_calls[i];
        if (ordered_frame_already_checked(s->frame)) continue;
        const int64_t mapped = known_build_id(O_NODES, s->target);
        if (mapped < 0 || mapped >= before.len ||
            !(cell64(owner_row(before, mapped, 64), 8) & 256)) continue;
        if (s->before < map->cut || s->after < s->before || s->after > map->end) goto reject;

        bool recorded = false;
        for (int64_t j = s->before; j < s->after; ++j) {
            if (edge_before_reuse(build_append_row(&worker, j), s)) {
                recorded = true;
                break;
            }
        }
        if (!recorded)
            insert[count++] = (RestoredEdge){s->before, i, s->target, s->token, s->frame};
    }

    qsort(insert, count, sizeof *insert, state_edge_compare);
    size_t next = 0, used = 0;
    state_projection_id = resolve_plain_projection_id;
    unresolved_relocation = false;
    for (int64_t i = map->cut; i <= map->end; ++i) {
        while (next < count && insert[next].at == i) {
            const RestoredEdge *s = &insert[next++];
            const int64_t row[] = {s->target, s->token, s->frame};
            uint8_t *dst = data + used++ * 24;
            memcpy(dst, row, 24);
            state_relocate(T_C_need_edges, dst);
            if (getenv("GOOSE_NATIVE_RELOCATION_SETS"))
                fprintf(stderr, "LIVE_DIRECT_EDGE_INSERT %" PRId64 " %" PRId64 " %" PRId64
                        " %" PRId64 "\n", i, cell64(dst, 0), cell64(dst, 8), cell64(dst, 16));
        }
        if (i == map->end) break;
        const uint8_t *row = build_append_row(&worker, i);
        const int64_t old = map->forward[i - map->cut];
        if ((old >= 0 && old < map->prior) || ordered_frame_already_checked(cell64(row, 16))) {
            forward[i - map->cut] = old < map->prior ? old : -1;
            ++removed;
            continue;
        }
        forward[i - map->cut] = map->prior + (int64_t)used;
        uint8_t *dst = data + used++ * 24;
        memcpy(dst, row, 24);
        state_relocate(T_C_need_edges, dst);
    }
    state_projection_id = NULL;
    if (unresolved_relocation || next != count) goto reject;
    memcpy(map->forward, forward, rows * sizeof *forward);
    map->final = map->prior + (int64_t)used;
    *out = (BuildRows){data, map->prior, map->final, 24};
    fprintf(stderr, "LIVE_DIRECT_EDGE_REPLAY %zu %zu %zu %zu\n", sites, removed, count, used);
    free(worker.data);
    free(forward);
    free(insert);
    return true;
reject:
    fprintf(stderr, "LIVE_DIRECT_EDGE_REJECT %zu %zu\n", sites, count);
    free(worker.data);
    free(forward);
    free(insert);
    free(data);
    return false;
}
