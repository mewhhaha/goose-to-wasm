static bool replay_event_equal(const OwnedEvent *a, const OwnedEvent *b) {
    return a->category == b->category && a->function == b->function &&
           a->first == b->first && a->last == b->last && a->next == b->next &&
           !memcmp(a->begin, b->begin, sizeof a->begin) && !memcmp(a->end, b->end, sizeof a->end);
}

static bool replay_check_exit(GRef p, GRef c, const OwnedEvent *event) {
    if (replay_installed) return true;
    if (replay_checked_start) {
        fprintf(stderr, "LIVE_REPLAY_CHECKED %" PRIu64 "\n", delta_ns() - replay_checked_start);
        replay_checked_start = 0;
    }
    if (!replay_staged_ok) return false;
    size_t cursor = 0, differences = 0;
    for (size_t i = 0; i < REPLAY_TABLES; i++) {
        const ReplayTablePlan *t = &replay_plan[i];
        OwnerRows table = owner_table(p, c, t->table);
        for (size_t j = 0; j < t->mutation_count; j++) {
            size_t bytes = (size_t)t->width;
            if (memcmp(owner_row(table, t->mutation_ids[j], t->width),
                       replay_staged->bytes + cursor, bytes)) {
                if (differences < 8)
                    fprintf(stderr, "LIVE_REPLAY_ORACLE_ROW %d %d\n", t->table, t->mutation_ids[j]);
                differences++;
            }
            cursor += bytes;
        }
        if (t->receiver_begin >= 0) {
            size_t bytes = replay_append_bytes(t, false);
            if (table.len != t->receiver_end ||
                memcmp(owner_row(table, t->receiver_begin, t->width), replay_staged->bytes + cursor, bytes)) {
                int64_t first = -1;
                if (table.len == t->receiver_end)
                    for (int64_t j = t->receiver_begin; j < table.len; j++)
                        if (memcmp(owner_row(table, j, t->width), replay_staged->bytes + cursor +
                                  (size_t)(j - t->receiver_begin) * t->width, (size_t)t->width)) {
                            first = j;
                            break;
                        }
                fprintf(stderr, "LIVE_REPLAY_ORACLE_TAIL %d %" PRId64 " %" PRId64 "\n",
                        t->table, table.len, first);
                differences++;
            }
            cursor += bytes;
        }
    }
    const OwnedTape *tape = &owned->side[WORKER];
    const ReplayPacket *pack = replay_packet;
    int32_t count = tape->count - replay_staged->root - 1;
    size_t sites = owned->sites - replay_staged->sites_at;
    size_t tape_diff = 0, site_diff = 0;
    for (int32_t i = 0; i < count && i < pack->event_count; i++) {
        const OwnedEvent *a = &event[i + 1], *b = &replay_staged->events[i];
        if (!replay_event_equal(a, b)) {
            if (tape_diff < 4)
                fprintf(stderr, "LIVE_REPLAY_ORACLE_EVENT %d %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                        i, a->category, b->category, a->function, b->function);
            tape_diff++;
        }
    }
    for (size_t i = 0; i < sites && i < pack->site_count; i++) {
        const OwnedSite *a = &owned->site[replay_staged->sites_at + i], *b = &replay_staged->sites[i];
        if (a->node != b->node || a->original != b->original || a->target != b->target ||
            a->token != b->token || a->frame != b->frame || a->before != b->before ||
            a->after != b->after || a->checked != b->checked)
            site_diff++;
    }
    fprintf(stderr, "LIVE_REPLAY_ORACLE %zu %d %d %zu %zu %zu %zu\n",
            differences, count, pack->event_count, tape_diff, sites, pack->site_count, site_diff);
    return false;
}
