static void checkpoint_show_shape(const char *name, const LiveNode *row, int64_t id) {
    fprintf(stderr, "LIVE_CHECKPOINT_SHAPE %s %" PRId64 " %" PRId32 " %" PRId32
                    " %" PRId64 " %" PRId32 " %" PRId32 "\n",
            name, id, row->kind, row->token, row->flags, row->type, row->symbol);
}

static void checkpoint_node_lengths(OwnerRows serial) {
    const int64_t prior = state.before[T_P_nodes].len;
    int64_t first = prior, end = serial.len < live_projected_len ? serial.len : live_projected_len;
    const LiveNode *reference = (const LiveNode *)serial.data;
    while (first < end && reference[first].kind == live_projected[first].kind &&
           reference[first].token == live_projected[first].token &&
           reference[first].flags == live_projected[first].flags)
        first++;
    fprintf(stderr, "LIVE_CHECKPOINT_NODE_LENGTH %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            prior, live_projected_len, serial.len, first);
    for (int64_t i = first; i < first + 8 && i < live_projected_len; ++i)
        checkpoint_show_shape("projection", &live_projected[i], i);
    for (int64_t i = first; i < first + 8 && i < serial.len; ++i)
        checkpoint_show_shape("ordered", &reference[i], i);
    const OwnedMap *map = &native_maps[O_NODES];
    const OwnedTape *t = &owned->side[WORKER];
    for (int64_t worker = map->first; worker < map->wlen; ++worker) {
        if (map->alias[worker - map->first] != first) continue;
        /* Allocation events nest, so the last owning event is the innermost. */
        for (int32_t i = t->count - 1; i >= 0; --i) {
            const OwnedEvent *event = &t->events[i];
            if (worker < event->begin[O_NODES] || worker >= event->end[O_NODES]) continue;
            fprintf(stderr, "LIVE_CHECKPOINT_NODE_OWNER %" PRId64 " %" PRId64
                            " %" PRId64 " %" PRId64 "\n",
                    worker, event->function, event->category, event->begin[O_NODES]);
            break;
        }
        break;
    }
}
