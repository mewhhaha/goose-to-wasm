/* Use the ordered result as an oracle to test unresolved reference pairs.
   These proposals are evidence for relocation and never installed. */
typedef struct {
    const uint8_t *worker, *ordered;
    uint8_t tags;
} BuildNodePair;
typedef struct {
    int64_t *forward, *inverse;
    int64_t cut, prior, worker_end, ordered_end;
    size_t pairs, conflicts;
} BuildAppendIds;

static BuildAppendIds build_append_ids[O_COUNT];
static bool build_compare_appends;

static int build_reference_domain(size_t field, uint8_t tags) {
    if (field == LF_INTEGER && (tags & TAG_QUALIFIER)) return O_TOKENS;
    if (field == LF_SYMBOL && (tags & TAG_NODE_SYMBOL)) return O_NODES;
    if (field == LF_AUX && (tags & TAG_TYPE_AUX)) return O_TYPES;
    if (field == LF_SCOPE && (tags & TAG_MEMBER_NAMESPACE)) return O_TOKENS;
    return live_fields[field].domain;
}

static int64_t build_field(const uint8_t *row, size_t field) {
    const size_t at = live_fields[field].offset;
    return live_fields[field].width == 8 ? cell64(row, at) : cell32(row, at);
}

static void build_append_seed(const BuildNodePair *pair) {
    for (size_t field = 0; field < LF_COUNT; ++field) {
        const int domain = build_reference_domain(field, pair->tags);
        const int64_t worker = build_field(pair->worker, field);
        const int64_t ordered = build_field(pair->ordered, field);
        if (domain < 0 || worker < 0) {
            if (worker != ordered) return;
            continue;
        }
        const BuildAppendIds *map = &build_append_ids[domain];
        if (worker < map->cut) {
            if (build_prefix_id(domain, worker) != ordered) return;
        } else if (worker >= map->worker_end || ordered < map->prior || ordered >= map->ordered_end)
            return;
    }
    for (size_t field = 0; field < LF_COUNT; ++field) {
        const int domain = build_reference_domain(field, pair->tags);
        if (domain < 0) continue;
        const int64_t worker = build_field(pair->worker, field);
        const int64_t ordered = build_field(pair->ordered, field);
        BuildAppendIds *map = &build_append_ids[domain];
        if (worker < map->cut) continue;
        int64_t *canonical = &map->forward[worker - map->cut];
        int64_t *local = &map->inverse[ordered - map->prior];
        if (*canonical == ordered && *local == worker) continue;
        if (*canonical >= 0 || *local >= 0) {
            map->conflicts++;
            continue;
        }
        *canonical = ordered;
        *local = worker;
        map->pairs++;
    }
}

static int64_t build_append_id(int domain, int64_t worker) {
    const BuildAppendIds *map = &build_append_ids[domain];
    if (!map->forward || worker < map->cut || worker >= map->worker_end) return -1;
    return map->forward[worker - map->cut];
}

static bool check_build_append_pairs(GRef p, GRef c, BuildNodePair *pairs, size_t count) {
    int64_t lengths[O_COUNT];
    owner_lengths(p, c, lengths);
    const int domains[] = {O_NODES, O_TYPES, O_SYMBOLS, O_SCOPES, O_TOKENS};
    for (size_t i = 0; i < DELTA_COUNT(domains); ++i) {
        const int domain = domains[i];
        const int64_t cut = build_meta->cut[own_table[domain]], prior = build_meta->ordered_start[domain];
        const int64_t end = build_meta->worker_end[domain], final = lengths[domain];
        if (end < cut || final < prior) return false;
        int64_t *forward = malloc(((size_t)(end - cut) + 1) * sizeof *forward);
        int64_t *inverse = malloc(((size_t)(final - prior) + 1) * sizeof *inverse);
        SPARSE_REQUIRE(forward && inverse);
        memset(forward, 0xff, (size_t)(end - cut) * sizeof *forward);
        memset(inverse, 0xff, (size_t)(final - prior) * sizeof *inverse);
        build_append_ids[domain] = (BuildAppendIds){
            .forward = forward, .inverse = inverse, .cut = cut, .prior = prior,
            .worker_end = end, .ordered_end = final,
        };
    }
    for (size_t i = 0; i < count; ++i) build_append_seed(&pairs[i]);
    uint64_t equal = 0, different = 0, unresolved = 0;
    for (size_t i = 0; i < count; ++i) {
        const BuildNodePair *pair = &pairs[i];
        bool missing = false, mismatch = false;
        for (size_t field = 0; field < LF_COUNT; ++field) {
            const int domain = build_reference_domain(field, pair->tags);
            const int64_t worker = build_field(pair->worker, field);
            const int64_t ordered = build_field(pair->ordered, field);
            int64_t expected = worker;
            if (domain >= 0 && worker >= 0) {
                expected = worker < build_meta->cut[own_table[domain]] ?
                    build_prefix_id(domain, worker) : build_append_id(domain, worker);
                if (expected < 0) { missing = true; continue; }
            }
            if (expected != ordered) mismatch = true;
        }
        equal += !missing && !mismatch;
        different += !missing && mismatch;
        unresolved += missing;
    }
    fprintf(stderr, "LIVE_BUILD_APPEND_COMPARE %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
            equal, different, unresolved);
    for (size_t i = 0; i < DELTA_COUNT(domains); ++i) {
        const int domain = domains[i];
        BuildAppendIds *map = &build_append_ids[domain];
        fprintf(stderr, "LIVE_BUILD_APPEND_MAP %d %" PRId64 " %" PRId64 " %zu %zu\n",
                domain, map->worker_end - map->cut, map->ordered_end - map->prior,
                map->pairs, map->conflicts);
        free(map->forward);
        free(map->inverse);
        *map = (BuildAppendIds){0};
    }
    return true;
}
