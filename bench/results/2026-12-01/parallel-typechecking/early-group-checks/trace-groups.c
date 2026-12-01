/* Report a sealed worker tape and the resolved calls and need edges it owns.
 * Event timestamps exclude the dump. This mode is for dependency analysis. */
static void trace_body_groups(GRef p, GRef c, const OwnedTape *t) {
    const char *path = getenv("GOOSE_GROUP_TRACE");
    if (!path) return;
    assert(profile_worker_overlap);
    char filename[4096];
    int written = snprintf(filename, sizeof filename, "%s.%" PRId64 ".tsv", path, stream_target);
    assert(written > 0 && (size_t)written < sizeof filename);
    FILE *out = fopen(filename, "wb");
    assert(out);
    OwnerRows frames = owner_table(p, c, own_table[O_FRAMES]);
    OwnerRows edges = owner_table(p, c, own_table[O_EDGES]);
    assert(frames.width == 16 && edges.width == 24);
    fprintf(out, "BASE\t%" PRId64 "\t%" PRId64 "\t%" PRId64 "\n",
            owned->base[O_NODES], owned->base[O_FRAMES], owned->base[O_EDGES]);
    for (int32_t i = 0; i < t->count; ++i) {
        const OwnedEvent *e = &t->events[i];
        if (e->category != 1 || !e->start_ns || !e->end_ns) continue;
        int64_t frame = e->begin[O_FRAMES];
        int64_t parent = -1;
        if (frame < e->end[O_FRAMES]) {
            assert(frame >= 0 && frame < frames.len);
            const uint8_t *row = owner_row(frames, frame, 16);
            assert(cell64(row, 0) == e->function);
            parent = cell64(row, 8);
        } else frame = -1;
        fprintf(out, "BODY\t%d\t%" PRId64 "\t%d\t%" PRId64 "\t%" PRId64
                "\t%" PRIu64 "\t%" PRIu64 "\t%" PRId64 "\t%" PRId64 "\n",
                i, e->function, t->overlap_tokens[i], frame, parent, e->start_ns, e->end_ns,
                e->begin[O_NODES], e->end[O_NODES]);
    }
    for (size_t i = 0; i < owned->sites; ++i) {
        const OwnedSite *s = &owned->site[i];
        fprintf(out, "CALL\t%" PRId64 "\t%" PRId64 "\t%" PRId64
                "\t%" PRId64 "\t%" PRId64 "\t%d\n",
                s->node, s->original, s->target, s->token, s->frame, s->checked);
    }
    for (int64_t i = owned->base[O_EDGES]; i < edges.len; ++i) {
        const uint8_t *row = owner_row(edges, i, 24);
        fprintf(out, "NEED\t%" PRId64 "\t%" PRId64 "\t%" PRId64 "\n",
                cell64(row, 0), cell64(row, 8), cell64(row, 16));
    }
    assert(fclose(out) == 0);
}
