static bool can_reparent_entry_frame(int64_t id, const uint8_t *row) {
    if (!direct_build_mode || id != build_meta->worker_frame ||
        !getenv("GOOSE_NATIVE_REPARENT_BUILD_FRAME")) return false;
    return !build_meta->worker_needs && !build_meta->ordered_needs &&
           cell64(row, 0) == BUILD_ORDERED_BODY && cell64(row, 8) == build_meta->worker_path &&
           build_meta->ordered_path >= 0 && build_meta->ordered_path < planned_ids[O_FRAMES].prior;
}

typedef struct { int64_t words[4]; } ProjectionKey;

static int projection_key_compare(const void *first, const void *second) {
    return memcmp(first, second, sizeof(ProjectionKey));
}

static void audit_projected_row_keys(int domain, const BuildRows *proposed, OwnerRows actual) {
    const size_t width = domain == O_FRAMES ? 16 : domain == O_RETURNS ? 32 :
                         (domain == O_EDGES || domain == O_EFFECTS) ? 24 : 0;
    if (!width || proposed->first > actual.len) return;
    const size_t wlen = (size_t)(proposed->end - proposed->first);
    const size_t plen = (size_t)(actual.len - proposed->first);
    ProjectionKey *w = calloc(wlen + 1, sizeof *w), *p = calloc(plen + 1, sizeof *p);
    SPARSE_REQUIRE(w && p);
    for (size_t i = 0; i < wlen; ++i)
        memcpy(&w[i], build_append_row(proposed, proposed->first + (int64_t)i), width);
    for (size_t i = 0; i < plen; ++i)
        memcpy(&p[i], owner_row(actual, proposed->first + (int64_t)i, proposed->width), width);
    qsort(w, wlen, sizeof *w, projection_key_compare);
    qsort(p, plen, sizeof *p, projection_key_compare);
    size_t wi = 0, pi = 0, equal = 0, printed = 0;
    while (wi < wlen && pi < plen) {
        const int cmp = projection_key_compare(&w[wi], &p[pi]);
        if (cmp && domain == O_EDGES && printed < 12) {
            const ProjectionKey *key = cmp < 0 ? &w[wi] : &p[pi];
            fprintf(stderr, "LIVE_EDGE_KEY %c %" PRId64 " %" PRId64 " %" PRId64 "\n",
                    cmp < 0 ? 'W' : 'P', key->words[0], key->words[1], key->words[2]);
            ++printed;
        }
        if (cmp <= 0) ++wi;
        if (cmp >= 0) ++pi;
        if (!cmp) ++equal;
    }
    fprintf(stderr, "LIVE_RELOC_SET %d %zu %zu %zu\n", domain, equal, wlen - equal, plen - equal);
    free(w);
    free(p);
}
