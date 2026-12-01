/* Exercise the existing native row relocator with the early worker's maps.
   Index links on specialization rows are rebuilt separately at commit. */
enum { CHECK_BINDING_WIDTH = 25 };

static const struct {
    int domain, table;
    size_t width, compared;
} plain_projection[] = {
    {O_BINDINGS, T_C_bindings, CHECK_BINDING_WIDTH, CHECK_BINDING_WIDTH},
    {O_BINDING_WORK, T_C_binding_work, CHECK_BINDING_WIDTH, CHECK_BINDING_WIDTH},
    {O_OPERATIONS, T_C_operation_functions, 8, 8},
    {O_RETURNS, T_C_return_roots, 40, 40},
    {O_SPECS, T_C_specializations, 56, 32},
};
static BuildRows plain_staged[DELTA_COUNT(plain_projection)];
static bool unresolved_relocation;

static int64_t resolve_plain_projection_id(int domain, int64_t id) {
    const int64_t canonical = known_build_id(domain, id);
    if (canonical < 0 && id >= 0) unresolved_relocation = true;
    return canonical;
}

static void stage_plain_projections(void) {
    for (size_t i = 0; i < DELTA_COUNT(plain_projection); ++i) {
        const int domain = plain_projection[i].domain, table = plain_projection[i].table;
        const size_t width = plain_projection[i].width;
        const BuildAllocationMap *map = &planned_ids[domain];
        BuildRows raw = {0};
        if (!read_build_appends(table, map->cut, map->end, width, &raw)) {
            fprintf(stderr, "LIVE_BUILD_VALUE_REJECT %d read\n", domain);
            continue;
        }
        int64_t next = map->prior;
        state_projection_id = resolve_plain_projection_id;
        size_t unresolved = 0, order = 0;
        for (int64_t w = map->cut; w < map->end; ++w) {
            const int64_t id = map->forward[w - map->cut];
            if (id >= 0 && id < map->prior) continue;
            if (id != next || id >= map->final) { order++; break; }
            uint8_t *into = raw.data + (size_t)(next - map->prior) * width;
            const uint8_t *in = build_append_row(&raw, w);
            if (into != in) memcpy(into, in, width);
            unresolved_relocation = false;
            state_relocate(table, into);
            unresolved += unresolved_relocation;
            next++;
        }
        state_projection_id = NULL;
        fprintf(stderr, "LIVE_BUILD_VALUE_STAGE %d %" PRId64 " %zu %zu\n",
                domain, next - map->prior, unresolved, order);
        if (unresolved || order || next != map->final) {
            free(raw.data);
            continue;
        }
        plain_staged[i] = (BuildRows){raw.data, map->prior, map->final, width};
    }
}

static void audit_plain_projections(GRef p, GRef c) {
    for (size_t i = 0; i < DELTA_COUNT(plain_projection); ++i) {
        BuildRows *proposed = &plain_staged[i];
        if (!proposed->data) continue;
        const int domain = plain_projection[i].domain;
        const OwnerRows actual = owner_table(p, c, plain_projection[i].table);
        const size_t compared = plain_projection[i].compared;
        size_t differing = 0, changed[56] = {0};
        SPARSE_REQUIRE(compared <= DELTA_COUNT(changed));
        for (int64_t id = proposed->first; id < proposed->end && id < actual.len; ++id) {
            const uint8_t *a = build_append_row(proposed, id);
            const uint8_t *b = owner_row(actual, id, proposed->width);
            if (!memcmp(a, b, compared)) continue;
            differing++;
            for (size_t off = 0; off < compared; ++off) changed[off] += a[off] != b[off];
        }
        for (size_t off = 0; off < compared; ++off)
            if (changed[off]) fprintf(stderr, "LIVE_BUILD_VALUE_FIELD %d %zu %zu\n", domain, off, changed[off]);
        fprintf(stderr, "LIVE_BUILD_VALUE_COMPARE %d %" PRId64 " %" PRId64 " %zu\n",
                domain, proposed->end - proposed->first, actual.len - proposed->first, differing);
        free(proposed->data);
        *proposed = (BuildRows){0};
    }
}
