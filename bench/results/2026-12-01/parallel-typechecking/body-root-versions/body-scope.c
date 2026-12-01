typedef struct {
    int64_t function;
    int32_t saved;
    bool active;
} PrepareBodyRoot;

static PrepareBodyRoot *prepare_body_roots;
static size_t prepare_body_root_count;

static void load_prepare_body_roots(void) {
    const char *path = getenv("GOOSE_NATIVE_PREPARE_BODY_ROOTS");
    if (!path) return;
    SPARSE_REQUIRE(getenv("GOOSE_NATIVE_PREPARE_ROOT_PREFIX") &&
                   getenv("GOOSE_NATIVE_PREPARE_DIFFERENCES"));
    FILE *f = fopen(path, "r");
    SPARSE_REQUIRE(f);
    size_t count;
    SPARSE_REQUIRE(fscanf(f, "%zu", &count) == 1 && count > 0 && count <= 4096);
    prepare_body_roots = calloc(count, sizeof *prepare_body_roots);
    SPARSE_REQUIRE(prepare_body_roots);
    for (size_t i = 0; i < count; ++i) {
        PrepareBodyRoot *entry = &prepare_body_roots[i];
        SPARSE_REQUIRE(fscanf(f, "%" SCNd64, &entry->function) == 1 &&
                       entry->function >= 0 &&
                       (!i || entry[-1].function < entry->function));
    }
    SPARSE_REQUIRE(fclose(f) == 0);
    prepare_body_root_count = count;
}

static PrepareBodyRoot *find_prepare_body_root(int64_t fn) {
    size_t lo = 0, hi = prepare_body_root_count;
    while (lo < hi) {
        size_t mid = lo + (hi - lo) / 2;
        if (prepare_body_roots[mid].function < fn) lo = mid + 1;
        else hi = mid;
    }
    if (lo == prepare_body_root_count || prepare_body_roots[lo].function != fn)
        return NULL;
    return &prepare_body_roots[lo];
}

static void prepare_body_root_boundary(GRef c, int64_t tag, int64_t fn, bool after) {
    if (!prepare_body_root_count || prepare_symbol_base < 0 ||
        owned_side != WORKER || stream_stage != 1 || !after ||
        (tag != 1 && tag != 2)) return;
    PrepareBodyRoot *entry = find_prepare_body_root(fn);
    if (!entry) return;

    OwnerRows heads = owner_rows(delta_ref(NULL, g_address(c), T_C_root_symbols));
    uint8_t *head = (uint8_t *)owner_row(heads, 3321, 4);
    int32_t current = cell32(head, 0), base = (int32_t)prepare_symbol_base;
    if (tag == 1) {
        SPARSE_REQUIRE(!entry->active);
        entry->saved = current;
        entry->active = true;
        state_put32(head, 0, base);
    } else {
        SPARSE_REQUIRE(entry->active && current == base);
        entry->active = false;
        state_put32(head, 0, entry->saved);
        fprintf(stderr, "LIVE_PREP_BODY_ROOT_VERSION %" PRId64 " %" PRId32
                        " %" PRId32 "\n", fn, base, entry->saved);
    }
}

static bool prepare_old_root_node(int64_t id) {
    size_t lo = 0, hi = sizeof old_root_nodes / sizeof *old_root_nodes;
    while (lo < hi) {
        size_t mid = lo + (hi - lo) / 2;
        if (old_root_nodes[mid] < id) lo = mid + 1;
        else hi = mid;
    }
    return lo < sizeof old_root_nodes / sizeof *old_root_nodes &&
           old_root_nodes[lo] == id;
}
