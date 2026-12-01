/* Translate the worker's new rows into a separate suffix. The ordered check
   can compare against this prediction without changing any proposed ID. */
static const struct {
    int domain, table;
    size_t width;
} build_projection[] = {
    {O_NODES, T_P_nodes, sizeof(LiveNode)},
    {O_TYPES, T_P_types, 173},
    {O_SYMBOLS, T_P_symbols, 112},
};

static BuildRows projected[DELTA_COUNT(build_projection)];

static bool translate_projected_node(uint8_t *row, uint8_t tags) {
    for (size_t field = 0; field < LF_COUNT; ++field) {
        const int domain = build_reference_domain(field, tags);
        if (domain < 0) continue;
        const int64_t old = build_field(row, field);
        if (old < 0) continue;
        const int64_t id = known_build_id(domain, old);
        const size_t at = live_fields[field].offset;
        const size_t width = live_fields[field].width;
        if (id < 0 || (width == 4 && id > INT32_MAX)) return false;
        if (width == 8) live_set_word(row, at, id);
        else state_put32(row, at, id);
    }
    return true;
}

static void stage_allocation_projection(void) {
    for (size_t i = 0; i < DELTA_COUNT(build_projection); ++i) {
        const int domain = build_projection[i].domain;
        const size_t width = build_projection[i].width;
        const BuildAllocationMap *map = &planned_ids[domain];
        BuildRows raw = {0};
        const size_t count = (size_t)(map->final - map->prior);
        if (!read_build_appends(build_projection[i].table, map->cut, map->end, width, &raw)) {
            fprintf(stderr, "LIVE_BUILD_PROJECT_REJECT %d read\n", domain);
            continue;
        }
        uint8_t *rows = malloc(count * width + 1);
        SPARSE_REQUIRE(rows);
        int64_t next = map->prior;
        for (int64_t w = map->cut; w < map->end; ++w) {
            const int64_t id = map->forward[w - map->cut];
            if (id >= 0 && id < map->prior) continue;
            if (id != next || id >= map->final) break;
            uint8_t *target = rows + (size_t)(next - map->prior) * width;
            memcpy(target, build_append_row(&raw, w), width);
            bool relocated;
            if (domain == O_NODES)
                relocated = translate_projected_node(target, build_tail_tags[w - map->cut]);
            else if (domain == O_TYPES)
                relocated = build_type_key(target);
            else
                relocated = build_symbol_key(target);
            if (!relocated) {
                fprintf(stderr, "LIVE_BUILD_PROJECT_REF %d %" PRId64 " %" PRId64 "\n",
                        domain, w, id);
                break;
            }
            next++;
        }
        free(raw.data);
        if (next != map->final) {
            fprintf(stderr, "LIVE_BUILD_PROJECT_REJECT %d %" PRId64 "\n", domain, next);
            free(rows);
            continue;
        }
        projected[i] = (BuildRows){rows, map->prior, map->final, width};
        fprintf(stderr, "LIVE_BUILD_PROJECT_STAGE %d %zu\n", domain, count);
    }
}

static void audit_allocation_projection(GRef p, GRef c) {
    for (size_t i = 0; i < DELTA_COUNT(build_projection); ++i) {
        BuildRows *test = &projected[i];
        if (!test->data) continue;
        const int domain = build_projection[i].domain;
        const OwnerRows actual = owner_table(p, c, build_projection[i].table);
        size_t equal = 0, differences = 0;
        size_t changed[256] = {0};
        SPARSE_REQUIRE(test->width <= sizeof changed / sizeof *changed);
        for (int64_t id = test->first; id < test->end && id < actual.len; ++id) {
            const uint8_t *staged = build_append_row(test, id);
            const uint8_t *ordered = owner_row(actual, id, test->width);
            size_t first = test->width;
            for (size_t at = 0; at < test->width; ++at) {
                // The normal commit rebuilds the symbol-name hash chains.
                if (domain == O_SYMBOLS && at >= 88 && at < 96) continue;
                if (staged[at] == ordered[at]) continue;
                if (first == test->width) first = at;
                changed[at]++;
            }
            if (first == test->width) {
                equal++;
                continue;
            }
            if (differences++ < 12)
                fprintf(stderr, "LIVE_BUILD_PROJECT_DIFFERENT %d %" PRId64 " %zu %u %u\n",
                        domain, id, first, staged[first], ordered[first]);
        }
        for (size_t at = 0; at < test->width; ++at)
            if (changed[at])
                fprintf(stderr, "LIVE_BUILD_PROJECT_FIELD %d %zu %zu\n",
                        domain, at, changed[at]);
        fprintf(stderr, "LIVE_BUILD_PROJECT_COMPARE %d %zu %zu %" PRId64 " %" PRId64 "\n",
                domain, equal, differences, test->end - test->first, actual.len - test->first);
        free(test->data);
        test->data = NULL;
    }
}
