/* A serial capture of the parsed pages changed between two checker boundaries.
   The capture and comparison are excluded from benchmark runs. */
static PrivatePrefix profile_before[PRIVATE_PREFIX_MAX];
static size_t profile_tables[PRIVATE_PREFIX_MAX], profile_count;

static void profile_parsed_start(int phase, GRef program) {
    const char *value = getenv("GOOSE_NATIVE_PRIVATE_PROFILE");
    if (!value) return;
    int wanted = !strcmp(value, "check") ? 2 : !strcmp(value, "globals") ? 4 : 0;
    SPARSE_REQUIRE(wanted);
    if (phase != wanted) return;
    const DeltaProgram *p = (const DeltaProgram *)g_address(program);
    const size_t tables[] = {T_P_nodes, T_P_types, T_P_node_extra_slots, T_P_node_extra_direct,
                             T_P_node_extras, T_P_symbols, T_P_type_links, T_P_type_buckets,
                             T_P_type_properties, T_P_enum_fixed_cache};
    for (size_t i = 0; i < sizeof tables / sizeof *tables; i++) {
        GArray a = sparse_array(p, NULL, tables[i]);
        size_t bytes = private_parsed_extent(&a);
        if (!bytes) continue;
        unsigned char *copy = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(copy != MAP_FAILED && profile_count < PRIVATE_PREFIX_MAX);
        memcpy(copy, a.data, bytes);
        profile_tables[profile_count] = tables[i];
        profile_before[profile_count++] = (PrivatePrefix){a.data, copy, bytes};
    }
}

static void profile_parsed_cut(const char *cut) {
    if (!profile_count) return;
    size_t page = (size_t)gs_page_size;
    bool done = !strcmp(cut, "demand");
    for (size_t i = 0; i < profile_count; i++) {
        PrivatePrefix item = profile_before[i];
        const size_t pages = item.length / page, table = profile_tables[i];
        size_t dirty = 0, runs = 0, start = 0;
        bool changed = false;
        for (size_t j = 0; j <= pages; j++) {
            bool different = j < pages && memcmp(item.base + j * page, item.copy + j * page, page);
            if (different) {
                dirty++;
                if (!changed) start = j;
            } else if (changed) {
                fprintf(stderr, "NATIVE_PARSE_RANGE %s %zu %zu %zu\n", cut, table, start, j);
                runs++;
            }
            changed = different;
        }
        fprintf(stderr, "NATIVE_PARSE_PROFILE %s %zu %zu %zu %zu\n", cut, table, pages, dirty, runs);
        if (done) SPARSE_REQUIRE(munmap(item.copy, item.length) == 0);
    }
    if (done) profile_count = 0;
}
