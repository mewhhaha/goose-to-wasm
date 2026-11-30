typedef struct {
    OwnedMap *map;
    bool *used;
    OwnerRows prior;
    LiveAppends worker;
} RewriteTable;

typedef struct {
    RewriteTable *table;
    int64_t worker, prior;
} RewriteStep;

typedef struct {
    RewriteTable nodes, scopes;
    const uint8_t *tags;
    RewriteStep steps[256];
    size_t size;
} RewriteMatcher;

static bool record_rewrite(RewriteMatcher *match, RewriteTable *table, int64_t worker, int64_t prior) {
    if (match->size == sizeof match->steps / sizeof match->steps[0]) return false;
    if (live_alias(table->map, table->used, worker, prior))
        match->steps[match->size++] = (RewriteStep){table, worker, prior};
    return true;
}

static void undo_rewrites(RewriteMatcher *match) {
    while (match->size) {
        RewriteStep step = match->steps[--match->size];
        OwnedMap *map = step.table->map;
        map->alias[step.worker - map->first] = -1;
        step.table->used[step.prior - map->first] = false;
    }
}

static bool match_rewrite(RewriteMatcher *match, int64_t worker, int64_t prior, size_t depth) {
    if (known_id_equal(O_NODES, worker, prior)) return true;
    RewriteTable *nodes = &match->nodes, *scopes = &match->scopes;
    const OwnedMap *map = nodes->map;
    if (depth == 32 || worker < map->first || worker >= map->wlen ||
        prior < map->first || prior >= map->plen ||
        map->alias[worker - map->first] >= 0 || nodes->used[prior - map->first])
        return false;

    const uint8_t *w = live_append(nodes->worker, worker);
    const uint8_t *p = owner_row(nodes->prior, prior, 64);
    uint8_t tag = match->tags[worker - nodes->worker.first];
    if (!same_rewrite(w, p, tag) || !record_rewrite(match, nodes, worker, prior))
        return false;
    for (size_t field = 24; field <= 44; field += 4)
        if (!match_rewrite(match, cell32(w, field), cell32(p, field), depth + 1))
            return false;

    int32_t a = cell32(w, 56), b = cell32(p, 56);
    if (tag & TAG_MEMBER_NAMESPACE) return known_id_equal(O_TOKENS, a, b);
    DeclarationScopePair path[64];
    size_t size = 0;
    if (!lexical_scope_path(scopes->worker, scopes->prior, scopes->used, a, b, path, &size))
        return false;
    while (size) {
        DeclarationScopePair step = path[--size];
        if (!record_rewrite(match, scopes, step.worker, step.prior))
            return false;
    }
    return true;
}
