enum { EMITTER_LOCAL_BUCKETS = 2048, EMITTER_EFFECT_LIMIT = PEER_MAX / PEER_EFFECT_HEADER };

static size_t emitter_local_bucket(int64_t slot, int64_t type, int64_t flags) {
    uint64_t hash = (uint64_t)slot * UINT64_C(0x9e3779b97f4a7c15) ^
                    (uint64_t)type * UINT64_C(0x94d049bb133111eb) ^
                    (uint64_t)flags * UINT64_C(0xbf58476d1ce4e5b9);
    return (size_t)((hash ^ (hash >> 32)) & (EMITTER_LOCAL_BUCKETS - 1));
}

static bool index_emitter_locals(const OwnerView *view, OwnerRows tokens, OwnerRows sources,
                                 const int64_t *packet, int64_t at, int64_t end,
                                 int64_t count, int64_t *roots) {
    int32_t heads[EMITTER_LOCAL_BUCKETS], next[EMITTER_EFFECT_LIMIT];
    const int64_t *request[EMITTER_EFFECT_LIMIT];
    for (size_t i = 0; i < EMITTER_LOCAL_BUCKETS; ++i) heads[i] = -1;
    for (int64_t i = 0; i < count; ++i) {
        if (end - at < PEER_EFFECT_HEADER) return false;
        const int64_t *row = packet + at;
        at += PEER_EFFECT_HEADER;
        if (row[7] < 0 || row[7] > KEY_WORDS || row[7] > end - at) return false;
        at += row[7];
        roots[i] = -1;
        if (row[0] != PEER_LOCAL || !row[7]) continue;
        const size_t bucket = emitter_local_bucket(row[1], row[2], row[6]);
        request[i] = row;
        next[i] = heads[bucket];
        heads[bucket] = (int32_t)i;
    }
    for (int64_t i = 0; i < view->symbols.len; ++i) {
        const uint8_t *candidate = owner_row(view->symbols, i, 112);
        const int64_t slot = cell64(candidate, 32);
        const int64_t type = cell64(candidate, 8);
        const int64_t flags = cell64(candidate, 40);
        const size_t bucket = emitter_local_bucket(slot, type, flags);
        bool has_source = false;
        int64_t file = -1, offset = -1;
        OwnerKey owner = {.valid = false};
        for (int32_t wanted = heads[bucket]; wanted >= 0; wanted = next[wanted]) {
            const int64_t *row = request[wanted];
            if (slot != row[1] || type != row[2] || flags != row[6] || roots[wanted] == -2) continue;
            if (!has_source) {
                if (!emitter_decl_site(tokens, sources, cell64(candidate, 0), &file, &offset)) break;
                has_source = true;
            }
            if (file != row[4] || offset != row[5]) continue;
            if (!owner.valid) owner = emitter_owner_key(view, cell64(candidate, 56));
            const int64_t *key = row + PEER_EFFECT_HEADER;
            if (owner.valid && owner.count == row[7] &&
                !memcmp(owner.word, key, (size_t)owner.count * sizeof *key))
                roots[wanted] = roots[wanted] == -1 ? i : -2;
        }
    }
    return true;
}
