/* The trace records writes and reads of inherited storage effects while
   both versions of the ordinary checker are live. */
typedef struct EffectCall {
    struct EffectCall *parent;
    int64_t call, callee;
} EffectCall;
static EffectCall *effect_call;
static int effect_trace = -1;

static bool effect_active(void) {
    if (!engine_join || engine_done) return false;
    if (effect_trace < 0) effect_trace = getenv("GOOSE_ENGINE_TRACE_EFFECTS") != NULL;
    return effect_trace != 0;
}

static int effect_root_bit(int64_t root) {
    static const int64_t roots[] = {5034, 5073, 5074, 5171, 5787, 5788, 5849, 5850};
    for (size_t i = 0; i < sizeof roots / sizeof *roots; ++i)
        if (root == roots[i]) return (int)i;
    return -1;
}

static int64_t trace_effect_before(GRef p, GRef c, int64_t root) {
    if (!effect_active() || effect_root_bit(root) < 0) return -1;
    return owner_table(p, c, T_C_effects).len;
}

static void trace_effect_after(GRef p, GRef c, int64_t root, int64_t kind, int64_t before) {
    char line[320];
    const int64_t after = owner_table(p, c, T_C_effects).len;
    if (after == before) return;
    SPARSE_REQUIRE(after == before + 1);
    const int64_t fn = ((const DeltaChecker *)g_address(c))->C_function_node;
    int length = snprintf(line, sizeof line, "LIVE_ENGINE_LANE_NOTE %d %" PRIu64
                         " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                         engine_side, delta_ns(), fn, root, kind,
                         effect_call ? effect_call->call : -1,
                         effect_call ? effect_call->callee : -1);
    SPARSE_REQUIRE(length > 0 && (size_t)length < sizeof line &&
                   write(STDERR_FILENO, line, (size_t)length) == length);
}

static uint64_t inherited_effects(GRef p, GRef c, int64_t fn, int32_t *count) {
    *count = 0;
    const OwnerRows heads = owner_table(p, c, T_C_effect_lists);
    const OwnerRows effects = owner_table(p, c, T_C_effects);
    if (fn < 0 || fn >= heads.len) return 0;
    const uint8_t *head = owner_row(heads, fn, 20);
    *count = cell32(head, 16);
    uint64_t mask = 0;
    for (int64_t next = cell64(head, 0); next >= 0;) {
        const uint8_t *row = owner_row(effects, next, 32);
        const int bit = effect_root_bit(cell64(row, 8));
        const int64_t kind = cell64(row, 16);
        if (bit >= 0 && (kind == 0 || kind == 2))
            mask |= UINT64_C(1) << (bit * 2 + (kind == 2));
        next = cell64(row, 24);
    }
    return mask;
}

static void trace_apply_effects(int64_t base, GRef p, GRef c, int64_t call,
                                int64_t callee, GRef args) {
    if (!effect_active()) {
        ordered_apply_effects(base, p, c, call, callee, args);
        return;
    }
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    DeltaProgram *program = (DeltaProgram *)g_address(p);
    const int64_t owner = checker->C_function_node;
    const g_t17 syntax = look_node(program, call), target = look_node(program, callee);
    int32_t count;
    const uint64_t mask = inherited_effects(p, c, callee, &count);
    char line[384];
    int length = snprintf(line, sizeof line, "LIVE_ENGINE_LANE_READ %d %" PRIu64
                          " %" PRId64 " %" PRId64 " %" PRId32 " %" PRId64 " %" PRId32
                          " %" PRId64 " %" PRId32 " %" PRIu64 "\n",
                          engine_side, delta_ns(), owner, call, syntax.f3, callee,
                          target.f3, target.f1 & 256, count, mask);
    SPARSE_REQUIRE(length > 0 && (size_t)length < sizeof line &&
                   write(STDERR_FILENO, line, (size_t)length) == length);
    EffectCall frame = {.parent = effect_call, .call = call, .callee = callee};
    effect_call = &frame;
    ordered_apply_effects(base, p, c, call, callee, args);
    effect_call = frame.parent;
}
