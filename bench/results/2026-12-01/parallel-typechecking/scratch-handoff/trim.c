/* A call leaves temporary list rows in the checker arenas. Keep the
   prefix owned by the caller and any suffix that escaped through a
   durable list. This runs before any worker table is packed. */
typedef struct {
    int64_t integer, binding_work, bindings, floats;
} WorkFloor;

typedef struct {
    int64_t first, last, count;
} ScratchList;

static int trim_build_work_level(void) {
    const char *value = getenv("GOOSE_NATIVE_ALLOC_TRIM_WORK");
    if (!value) return 0;
    if (!strcmp(value, "integer")) return 1;
    if (!strcmp(value, "both")) return 2;
    abort();
}

static WorkFloor live_work_floor(const DeltaChecker *checker) {
    return (WorkFloor){owner_rows(checker->C_integer_work).len,
                       owner_rows(checker->C_binding_work).len,
                       owner_rows(checker->C_bindings).len,
                       owner_rows(checker->C_contextual_floats).len};
}

static ScratchList scratch_list(const void *packed) {
    ScratchList row;
    memcpy(&row, packed, sizeof row);
    return row;
}

static ScratchList loop_values(OwnerRows loops, int64_t index) {
    // CheckLoop's first four fields are i64. Its fifth field is values.
    SPARSE_REQUIRE(loops.width >= 32 + (int64_t)sizeof(ScratchList));
    return scratch_list(owner_row(loops, index, loops.width) + 32);
}

static bool scratch_keeps_prefix(ScratchList list, int64_t floor) {
    if (!list.count) return list.first < 0 && list.last < 0;
    return list.first >= 0 && list.first < floor && list.last >= 0 && list.last < floor;
}

static void detach_scratch_tail(OwnerRows rows, ScratchList list, int64_t floor) {
    if (list.last >= 0 && cell64(owner_row(rows, list.last, 16), 8) >= floor)
        live_set_word((uint8_t *)owner_row(rows, list.last, 16), 8, -1);
}

static int64_t trim_integer_work(DeltaChecker *checker, WorkFloor floor) {
    OwnerRows rows = owner_rows(checker->C_integer_work);
    if (rows.len <= floor.integer) return 0;
    if (rows.width != 16 || checker->C_type_chain >= floor.integer ||
        owner_rows(checker->C_pointees).len) return -1;
    ScratchList lists[] = {
        scratch_list(&checker->C_implicit_types), scratch_list(&checker->C_defers),
        scratch_list(&checker->C_defer_mentions), scratch_list(&checker->C_default_fields),
    };
    _Static_assert(sizeof(checker->C_default_fields) == sizeof(ScratchList), "CheckList layout");
    OwnerRows loops = owner_rows(checker->C_loop_stack);
    if (checker->C_loop_count < 0 || checker->C_loop_count > loops.len) return -1;
    for (size_t i = 0; i < DELTA_COUNT(lists); ++i)
        if (!scratch_keeps_prefix(lists[i], floor.integer)) return -1;
    for (int64_t i = 0; i < checker->C_loop_count; ++i)
        if (!scratch_keeps_prefix(loop_values(loops, i), floor.integer)) return -1;
    for (size_t i = 0; i < DELTA_COUNT(lists); ++i)
        detach_scratch_tail(rows, lists[i], floor.integer);
    for (int64_t i = 0; i < checker->C_loop_count; ++i)
        detach_scratch_tail(rows, loop_values(loops, i), floor.integer);
    checker->C_list_first = -1;
    checker->C_list_other_first = -1;
    g_set_len(checker->C_integer_work, 3, -1, 0, floor.integer);
    return rows.len - floor.integer;
}

static int64_t trim_binding_work(DeltaChecker *checker, WorkFloor floor) {
    OwnerRows work = owner_rows(checker->C_binding_work);
    if (work.len <= floor.binding_work) return 0;
    if (owner_rows(checker->C_contextual_floats).len != floor.floats) return -1;
    OwnerRows bindings = owner_rows(checker->C_bindings);
    if (bindings.width != 25 || floor.bindings > bindings.len) return -1;
    // The durable binding slice uses its stored count. Its copied next
    // field points back into temporary binding work and is never read.
    for (int64_t i = floor.bindings; i < bindings.len; ++i) {
        uint8_t *row = (uint8_t *)owner_row(bindings, i, 25);
        if (cell64(row, 16) >= floor.binding_work) live_set_word(row, 16, -1);
    }
    g_set_len(checker->C_binding_work, 3, -1, 0, floor.binding_work);
    return work.len - floor.binding_work;
}

static void trim_build_work(DeltaChecker *checker, WorkFloor floor, int level, char side) {
    const uint64_t start = delta_ns();
    const int64_t integers = trim_integer_work(checker, floor);
    const int64_t bindings = level > 1 ? trim_binding_work(checker, floor) : 0;
    fprintf(stderr, "LIVE_BUILD_TRIM_WORK %c %" PRId64 " %" PRId64 " %" PRIu64 "\n",
            side, integers, bindings, delta_ns() - start);
}

static void trim_delta_worker(void *checker) {
    const int level = trim_build_work_level();
    if (!level) return;
    WorkFloor floor = {delta_before[T_C_integer_work].array.len,
                       delta_before[T_C_binding_work].array.len,
                       delta_before[T_C_bindings].array.len,
                       delta_before[T_C_contextual_floats].array.len};
    trim_build_work(checker, floor, level, 'L');
}
