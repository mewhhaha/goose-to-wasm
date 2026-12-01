typedef struct {
    int64_t first;
    size_t copies;
} PrepareCopyRoot;

static PrepareCopyRoot *prepare_copy_root;
static const int32_t copy_root_contents[][2] = {{789, 0}, {4765, 1}, {3116, 1}};

static int64_t prepare_copy_root_head(GRef c, int64_t source, int64_t head) {
    if (!prepare_copy_root || owned_side != WORKER || stream_stage != 1 || source != -4827)
        return head;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    if (checker->C_function_node != 1319713) return head;

    const size_t count = sizeof copy_root_contents / sizeof *copy_root_contents;
    if (prepare_copy_root->first < 0) {
        OwnerRows roots = prepare_roots(c);
        SPARSE_REQUIRE(head >= 0 && head < roots.len);
        const uint8_t *old = owner_row(roots, head, 16);
        SPARSE_REQUIRE(cell32(old, 0) == source && cell32(old, 4) == copy_root_contents[0][0] &&
                       cell32(old, 8) == copy_root_contents[0][1] && cell32(old, 12) == -1);
        GRef rows = delta_ref(NULL, g_address(c), T_C_roots);
        const int64_t first = roots.len, last = first + (int64_t)count;
        SPARSE_REQUIRE(last <= INT32_MAX);
        g_reserve(rows, 3, -1, 0, 16, last);
        g_set_len(rows, 3, -1, 0, last);
        roots = prepare_roots(c);
        for (size_t i = 0; i < count; ++i) {
            int32_t row[] = {(int32_t)source, copy_root_contents[i][0], copy_root_contents[i][1],
                             i ? (int32_t)(first + (int64_t)i - 1) : -1};
            memcpy((uint8_t *)owner_row(roots, first + (int64_t)i, 16), row, sizeof row);
        }
        prepare_copy_root->first = first;
    }
    prepare_copy_root->copies++;
    return prepare_copy_root->first + (int64_t)count - 1;
}

static void verify_prepare_copy_root(void) {
    if (!prepare_copy_root || stream_stage != 1) return;

    OwnedMap *map = &native_maps[O_ROOTS];
    OwnerRows heads = state.before[T_C_root_symbols], rows = state.before[T_C_roots];
    int64_t at = cell32(owner_row(heads, 4826, 4), 0);
    int64_t ordered[sizeof copy_root_contents / sizeof *copy_root_contents];
    const size_t count = sizeof ordered / sizeof *ordered;
    const int64_t first = prepare_copy_root->first;
    fprintf(stderr, "LIVE_PREP_COPY_INPUT %" PRId64 " %zu\n",
            first, prepare_copy_root->copies);
    SPARSE_REQUIRE(prepare_copy_root->copies > 0 &&
                   first >= map->first && first + (int64_t)count <= map->wlen);
    for (size_t i = count; i > 0; --i) {
        SPARSE_REQUIRE(at >= map->first && at < map->plen);
        const uint8_t *row = owner_row(rows, at, 16);
        SPARSE_REQUIRE(cell32(row, 0) == -4827 && cell32(row, 4) == copy_root_contents[i - 1][0] &&
                       cell32(row, 8) == copy_root_contents[i - 1][1]);
        ordered[i - 1] = at;
        at = cell32(row, 12);
    }
    SPARSE_REQUIRE(at == -1);
    // Keep these verified immutable reads as separate rows. The worker's
    // regular producer can reuse an ordered head with a different local tail.
    SPARSE_REQUIRE(!map_complete[O_ROOTS]);
    for (size_t i = 0; i < count; ++i) {
        const int64_t local = first + (int64_t)i;
        const uint8_t *source = state_worker_row(T_C_roots, local, NULL);
        const uint8_t *target = owner_row(rows, ordered[i], 16);
        SPARSE_REQUIRE(source && !memcmp(source, target, 12) &&
                       cell32(source, 12) == (i ? local - 1 : -1));
        map->alias[local - map->first] = -1;
    }
    fprintf(stderr, "LIVE_PREP_COPY_VERSION %" PRId64 " %" PRId64 " %zu\n",
            first, ordered[count - 1], prepare_copy_root->copies);
}
