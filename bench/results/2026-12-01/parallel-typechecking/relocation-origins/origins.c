static OwnedTape *relocation_ordered;
static int64_t relocation_function = -1;

static void begin_relocation_trace(GRef p, GRef c) {
    const char *selected = getenv("GOOSE_NATIVE_RELOCATION_TRACE");
    if (!selected || !allocation_plan_ready) return;
    char *end;
    relocation_function = strtoll(selected, &end, 10);
    if (end == selected || *end || relocation_function < 0) abort();
    relocation_ordered = calloc(1, sizeof *relocation_ordered);
    SPARSE_REQUIRE(relocation_ordered);
    begin_build_journal(p, c, false);
    build_record_tape = relocation_ordered;
}

static void trace_relocation_tree(const OwnedTape *tape, char role) {
    bool *selected = calloc((size_t)tape->count + 1, sizeof *selected);
    SPARSE_REQUIRE(selected);
    int32_t *parents = malloc(((size_t)tape->count + 1) * sizeof *parents);
    SPARSE_REQUIRE(parents);
    for (int32_t i = 0; i < tape->count; ++i) parents[i] = -1;
    for (int32_t i = 0; i < tape->count; ++i)
        for (int32_t child = tape->events[i].first; child >= 0; child = tape->events[child].next)
            parents[child] = i;
    for (int32_t i = 0; i < tape->count; ++i) {
        const OwnedEvent *event = &tape->events[i];
        if (event->function != relocation_function &&
            (parents[i] < 0 || !selected[parents[i]])) continue;
        selected[i] = true;
        const OwnerKey *key = find_owner_key(tape->keys, tape->key_count, event->function);
        fprintf(stderr, "LIVE_RELOC_EVENT %c %d %d %" PRId64 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                role, i, parents[i], event->category, event->function,
                event->begin[O_NODES], event->end[O_NODES],
                span_length(owner_span(tape, i, O_NODES), 0, tape->lengths[O_NODES]),
                span_length(owner_span(tape, i, O_TYPES), 0, tape->lengths[O_TYPES]),
                key && key->count > 1 ? key->word[1] : -1);
    }
    free(parents);
    free(selected);
}

static void trace_shift_rows(int64_t before, int64_t at, int64_t offset) {
    const BuildAllocationMap *map = &planned_ids[O_NODES];
    const BuildAppendIds *proof = &build_append_ids[O_NODES];
    BuildRows worker = {0};
    if (!read_build_appends(T_P_nodes, map->cut, map->end, 64, &worker)) return;
    const int64_t first = before + 1 > map->cut ? before + 1 : map->cut;
    if (at - first > 8192) {
        free(worker.data);
        return;
    }
    fprintf(stderr, "LIVE_RELOC_SHIFT %" PRId64 " %" PRId64 " %" PRId64 "\n", first, at, offset);
    for (int64_t id = first; id <= at && id < map->end; ++id) {
        if (map->forward[id - map->cut] < map->prior) continue;
        const uint8_t *row = build_append_row(&worker, id);
        const OwnedEvent *owner = build_row_owner(O_NODES, id);
        const int64_t proven = proof->forward ? proof->forward[id - proof->cut] : -1;
        fprintf(stderr, "LIVE_RELOC_NODE %" PRId64 " %" PRId64 " %" PRId64
                " %" PRId32 " %" PRId32 " %" PRId32 " %" PRId32 " %" PRId32 " %" PRId32
                " %" PRId64 " %" PRId64 "\n", id, map->forward[id - map->cut], proven,
                cell32(row, 16), cell32(row, 20), cell32(row, 24), cell32(row, 36),
                cell32(row, 48), cell32(row, 52),
                owner ? owner->category : -1, owner ? owner->function : -1);
    }
    free(worker.data);
}
