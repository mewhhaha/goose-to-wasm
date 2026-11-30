/* Pair worker-owned bindings from compatible nodes before assigning new IDs. */
static int anchor_domain(int field) {
    static const int domains[] = {O_TYPES, O_SYMBOLS, O_SCOPES};
    return domains[field];
}

static void capture_node_anchor(uint32_t index, const LiveNode *prior, const LiveNode *row,
                                uint8_t tags) {
    if (!owned || !capture_node_anchors) return;
    const int32_t old[] = {prior->type, prior->symbol, prior->scope};
    const int32_t value[] = {row->type, row->symbol, row->scope};
    unsigned changed = 0;
    for (int f = 0; f < 3; f++) {
        if (f == 1 && (tags & TAG_NODE_SYMBOL)) continue;
        if (old[f] != value[f] && value[f] >= owned->base[anchor_domain(f)]) changed |= 1U << f;
    }
    if (!changed) return;
    SPARSE_REQUIRE(owned->anchors < OWN_ANCHORS);
    NodeAnchor candidate = {.node=index, .kind=row->kind, .token=row->token, .changed=changed};
    memcpy(candidate.old, old, sizeof old);
    memcpy(candidate.value, value, sizeof value);
    owned->anchor[owned->anchors++] = candidate;
}

typedef struct {
    int32_t *worker, *prior;
    bool *used;
} AnchorMap;

static void anchor_add(AnchorMap *a, int domain, int32_t local, int32_t prior) {
    OwnedMap *m = &native_maps[domain];
    if (local < m->first || local >= m->wlen || prior < m->first || prior >= m->plen) return;
    int32_t *w = &a->worker[local - m->first], *p = &a->prior[prior - m->first];
    if (*w == -1) *w = prior;
    else if (*w != prior) *w = -2;
    if (*p == -1) *p = local;
    else if (*p != local) *p = -2;
}

static void refine_node_anchors(GRef p, GRef c) {
    if (!capture_node_anchors) return;
    AnchorMap counts[3];
    for (int f = 0; f < 3; f++) {
        OwnedMap *m = &native_maps[anchor_domain(f)];
        size_t left = (size_t)(m->wlen - m->first), right = (size_t)(m->plen - m->first);
        counts[f] = (AnchorMap){malloc((left + 1)*sizeof(int32_t)),
                                 malloc((right + 1)*sizeof(int32_t)), live_prior_usage(m)};
        SPARSE_REQUIRE(counts[f].worker && counts[f].prior);
        memset(counts[f].worker, 0xff, left * sizeof(int32_t));
        memset(counts[f].prior, 0xff, right * sizeof(int32_t));
    }
    OwnerRows parent = owner_table(p, c, T_P_nodes);
    for (size_t i = 0; i < owned->anchors; i++) {
        const NodeAnchor *a = &owned->anchor[i];
        const uint8_t *row = owner_row(parent, a->node, 64);
        if (cell32(row, 16) != a->kind || cell32(row, 20) != a->token) continue;
        for (int f = 0; f < 3; f++) {
            if (!(a->changed & (1U << f))) continue;
            int32_t prior = cell32(row, 48 + f * 4);
            if (prior != a->old[f]) anchor_add(&counts[f], anchor_domain(f), a->value[f], prior);
        }
    }
    const OwnedMap *nodes = &native_maps[O_NODES], *tokens = &native_maps[O_TOKENS];
    LiveAppends local = live_appends(T_P_nodes);
    const uint8_t *tags = native_shared->data + native_shared->node_tags;
    for (int64_t i = nodes->first; i < nodes->wlen; i++) {
        int64_t j = nodes->alias[i - nodes->first];
        if (j < 0) continue;
        const uint8_t *a = live_append(local, i), *b = owner_row(parent, j, 64);
        if (cell32(a, 16) != cell32(b, 16)) continue;
        int32_t tok = cell32(a, 20);
        if (tok >= tokens->first && tok < tokens->wlen && tokens->alias[tok - tokens->first] >= 0)
            tok = (int32_t)tokens->alias[tok - tokens->first];
        if (tok != cell32(b, 20)) continue;
        for (int f = 0; f < 3; f++) {
            if (f == 1 && (tags[i - nodes->first] & TAG_NODE_SYMBOL)) continue;
            anchor_add(&counts[f], anchor_domain(f), cell32(a, 48 + f * 4), cell32(b, 48 + f * 4));
        }
    }
    size_t added[3] = {0};
    for (int f = 0; f < 3; f++) {
        OwnedMap *m = &native_maps[anchor_domain(f)];
        AnchorMap *a = &counts[f];
        for (int64_t i = m->first; i < m->wlen; i++) {
            int32_t j = a->worker[i - m->first];
            if (m->alias[i - m->first] >= 0 || j < 0 ||
                a->used[j - m->first] || a->prior[j - m->first] != i) continue;
            added[f] += live_alias(m, a->used, i, j);
        }
        free(a->worker);
        free(a->prior);
        free(a->used);
    }
    fprintf(stderr, "LIVE_ANCHOR_ALIASES %zu %zu %zu %zu\n",
            owned->anchors, added[0], added[1], added[2]);
}
