/* Identify node appends from a repeated check using its already checked
   destination body. This mapping is audited before it can be installed. */
static bool refine_allocation_nodes(GRef p, GRef c);

static void propose_repeated_node(const uint8_t *worker, const uint8_t *prior, uint8_t tags,
                                  const uint8_t *eligible, int64_t *inverse,
                                  int64_t *queue, size_t *count) {
    BuildAllocationMap *nodes = &planned_ids[O_NODES];
    int64_t from[LF_COUNT], into[LF_COUNT];
    size_t pairs = 0;
    for (size_t field = 0; field < LF_COUNT; ++field) {
        const int domain = build_reference_domain(field, tags);
        const int64_t a = build_field(worker, field), b = build_field(prior, field);
        if (domain < 0 || a < 0) {
            if (a != b) return;
            continue;
        }
        const int64_t cut = build_meta->cut[own_table[domain]];
        if (a < cut) {
            if (build_prefix_id(domain, a) != b) return;
            continue;
        }
        const BuildAllocationMap *refs = &planned_ids[domain];
        if (!refs->forward || a >= refs->end || b < 0 || b >= refs->prior) return;
        const int64_t mapped = refs->forward[a - refs->cut];
        if (mapped >= 0) {
            if (mapped != b) return;
            continue;
        }
        // A type, scope or symbol may still need an independent alias. Its
        // unresolved reference offers no evidence for a new node pair.
        if (domain != O_NODES) continue;
        const int64_t index = a - nodes->cut;
        if (!eligible[index] || nodes->blocked[index] || inverse[b] >= 0) return;
        for (size_t i = 0; i < pairs; ++i)
            if ((from[i] == index) != (into[i] == b)) return;
        from[pairs] = index;
        into[pairs++] = b;
    }
    for (size_t i = 0; i < pairs; ++i) {
        if (nodes->forward[from[i]] >= 0) continue;
        nodes->forward[from[i]] = into[i];
        inverse[into[i]] = from[i];
        queue[(*count)++] = from[i];
    }
}

static bool refine_allocation_nodes(GRef p, GRef c) {
    BuildAllocationMap *map = &planned_ids[O_NODES];
    const OwnerRows ordered = owner_table(p, c, T_P_nodes);
    const size_t count = (size_t)(map->end - map->cut);
    const size_t bytes = count * sizeof(LiveNode);
    uint8_t *eligible = calloc(count + 1, 1);
    uint8_t *saved = malloc(bytes + 1);
    int64_t *inverse = malloc(((size_t)map->prior + 1) * sizeof *inverse);
    int64_t *queue = malloc((count + 1) * sizeof *queue);
    SPARSE_REQUIRE(eligible && saved && inverse && queue);
    memset(inverse, 0xff, (size_t)map->prior * sizeof *inverse);
    for (size_t i = 0; i < count; ++i)
        if (map->forward[i] >= 0) inverse[map->forward[i]] = (int64_t)i;

    const OwnedTape *branch = &build_journal->branch;
    size_t checked_owners = 0;
    for (int32_t i = 0; i < branch->count; ++i) {
        const OwnedEvent *event = &branch->events[i];
        if (event->category != 1 || event->function < 0 || event->function >= map->cut) continue;
        const int64_t canonical = build_prefix_id(O_NODES, event->function);
        if (canonical < 0 || canonical >= ordered.len) continue;
        const uint8_t *function = owner_row(ordered, canonical, sizeof(LiveNode));
        if (!(cell64(function, 8) & 256)) continue;
        OwnerSpan rows = owner_span(branch, i, O_NODES);
        int64_t first, end;
        checked_owners++;
        while (owner_span_next(&rows, &first, &end)) {
            if (first < map->cut || end > map->end) continue;
            memset(eligible + first - map->cut, 1, (size_t)(end - first));
        }
    }

    const uint8_t *packet = (const uint8_t *)build_packet;
    const uint64_t length = build_packet->size;
    size_t cursor = sizeof *build_packet + sizeof(DeltaProgram) + sizeof(DeltaChecker);
    size_t needed = 0, tag = 0, aliases = 0;
    const uint64_t offset = (uint64_t)map->cut * sizeof(LiveNode);
    bool ok = false;
    for (int table = 0; table <= T_P_nodes; ++table) {
        DeltaTable header;
        if (cursor > length || length - cursor < sizeof header) goto done;
        memcpy(&header, packet + cursor, sizeof header);
        cursor += sizeof header;
        for (uint64_t r = 0; r < header.ranges; ++r) {
            DeltaRange record;
            if (length - cursor < sizeof record) goto done;
            memcpy(&record, packet + cursor, sizeof record);
            cursor += sizeof record;
            if (record.size > length - cursor || record.size > UINT64_MAX - record.offset)
                goto done;
            if (table == T_P_nodes) {
                if (header.width != (int64_t)sizeof(LiveNode) ||
                    record.offset % sizeof(LiveNode) || record.size % sizeof(LiveNode) ||
                    record.offset + record.size > (uint64_t)map->end * sizeof(LiveNode))
                    goto done;
                for (uint64_t pos = record.offset; pos < record.offset + record.size;
                     pos += sizeof(LiveNode), ++tag) {
                    const uint8_t *row = packet + cursor + pos - record.offset;
                    const int64_t id = (int64_t)(pos / sizeof(LiveNode));
                    if (id >= map->cut) {
                        if (pos != offset + needed) goto done;
                        memcpy(saved + needed, row, sizeof(LiveNode));
                        needed += sizeof(LiveNode);
                        continue;
                    }
                    int64_t dst = build_prefix_id(O_NODES, id);
                    if (dst >= 0 && dst < ordered.len)
                        propose_repeated_node(row, owner_row(ordered, dst, sizeof(LiveNode)),
                                              build_node_tags[tag], eligible, inverse, queue, &aliases);
                }
            }
            cursor += record.size;
        }
        if (table != T_P_nodes) continue;
        if (header.shared_tail) {
            const BodyTail *file = &build_meta->tails[T_P_nodes];
            if (file->first != offset + needed || header.shared_tail != bytes - needed ||
                !delta_pread(delta_prepared_tail_fd, saved + needed, bytes - needed, (off_t)file->offset))
                goto done;
            needed = bytes;
        }
        if (needed != bytes) goto done;
    }
    const size_t seeds = aliases;
    for (size_t i = 0; i < aliases; ++i) {
        const int64_t local = queue[i], dst = map->forward[local];
        propose_repeated_node(saved + local * sizeof(LiveNode), owner_row(ordered, dst, sizeof(LiveNode)),
                              build_tail_tags[local], eligible, inverse, queue, &aliases);
    }
    fprintf(stderr, "LIVE_BUILD_ALLOC_REUSE %zu %zu %zu\n", checked_owners, seeds, aliases);
    ok = true;

done:
    if (!ok) {
        for (size_t i = 0; i < aliases; ++i) map->forward[queue[i]] = -1;
        fputs("LIVE_BUILD_ALLOC_REUSE_REJECT\n", stderr);
    }
    free(queue);
    free(inverse);
    free(saved);
    free(eligible);
    return ok;
}
