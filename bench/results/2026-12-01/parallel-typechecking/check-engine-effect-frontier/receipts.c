enum { EFFECT_MAX = 256, EFFECT_SLOTS = 3 };
enum EffectMode { EFFECT_NONE, EFFECT_RECORD, EFFECT_FROZEN, EFFECT_LIVE };
typedef struct {
    int64_t root, kind;
} EffectEntry;
typedef struct {
    int64_t count;
    uint64_t published;
    EffectEntry entries[EFFECT_MAX];
} EffectReceipt;

static const int64_t effect_callees[] = {265628, 260159, 280451};
static int64_t effect_focus = -1;
static enum EffectMode effect_mode;
static EffectReceipt *effect_receipts;
static const char *effect_path;
static bool effect_report;

static int effect_slot(int64_t callee) {
    for (size_t i = 0; i < EFFECT_SLOTS; ++i)
        if (callee == effect_callees[i]) return (int)i;
    return -1;
}

static void effect_receipts_start(void) {
    const char *mode = getenv("GOOSE_ENGINE_EFFECT_MODE");
    if (!mode) return;
    effect_path = getenv("GOOSE_ENGINE_EFFECT_PATH");
    effect_mode = !strcmp(mode, "record") ? EFFECT_RECORD :
                  !strcmp(mode, "frozen") ? EFFECT_FROZEN : EFFECT_LIVE;
    effect_report = getenv("GOOSE_ENGINE_EFFECT_REPORT") != NULL;
    effect_receipts = mmap(NULL, EFFECT_SLOTS * sizeof *effect_receipts, PROT_READ | PROT_WRITE,
                           MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(effect_receipts != MAP_FAILED);
    if (effect_mode == EFFECT_FROZEN) {
        SPARSE_REQUIRE(effect_path);
        FILE *file = fopen(effect_path, "rbe");
        SPARSE_REQUIRE(file && fread(effect_receipts, sizeof *effect_receipts, EFFECT_SLOTS, file) == EFFECT_SLOTS);
        SPARSE_REQUIRE(fclose(file) == 0);
        for (size_t i = 0; i < EFFECT_SLOTS; ++i)
            SPARSE_REQUIRE(effect_receipts[i].count > 0 && effect_receipts[i].count <= EFFECT_MAX);
    }
}

static void effect_receipts_finish(void) {
    if (!effect_receipts) return;
    if (effect_mode == EFFECT_RECORD) {
        SPARSE_REQUIRE(effect_path);
        FILE *file = fopen(effect_path, "wbe");
        SPARSE_REQUIRE(file && fwrite(effect_receipts, sizeof *effect_receipts, EFFECT_SLOTS, file) == EFFECT_SLOTS);
        SPARSE_REQUIRE(fclose(file) == 0);
    }
    SPARSE_REQUIRE(munmap(effect_receipts, EFFECT_SLOTS * sizeof *effect_receipts) == 0);
    effect_receipts = NULL;
}

static void effect_body_enter(int64_t fn, int64_t *saved) {
    *saved = effect_focus;
    if (fn == 244625 || fn == 286275 || fn == 294074)
        effect_focus = fn;
}

static int64_t effect_read_list(GRef p, GRef c, int64_t callee, EffectEntry *entries) {
    const OwnerRows heads = owner_table(p, c, T_C_effect_lists);
    if (callee >= heads.len) return 0;
    const uint8_t *head = owner_row(heads, callee, 20);
    const int64_t count = cell32(head, 16);
    if (count < 0 || count > EFFECT_MAX) return -1;
    const OwnerRows effects = owner_table(p, c, T_C_effects);
    int64_t next = cell64(head, 0);
    for (int64_t i = 0; i < count; ++i) {
        if (next < 0 || next >= effects.len) return -1;
        const uint8_t *row = owner_row(effects, next, 32);
        entries[i] = (EffectEntry){cell64(row, 8), cell64(row, 16)};
        next = cell64(row, 24);
    }
    return next < 0 ? count : -1;
}

static void effect_body_leave(GRef p, GRef c, int64_t fn, int64_t saved) {
    effect_focus = saved;
    if (!effect_receipts || engine_side || effect_mode == EFFECT_FROZEN) return;
    const int slot = effect_slot(fn);
    if (slot < 0 || effect_receipts[slot].published ||
        !(look_node((DeltaProgram *)g_address(p), fn).f1 & 256)) return;
    EffectReceipt *packet = &effect_receipts[slot];
    packet->count = effect_read_list(p, c, fn, packet->entries);
    __atomic_store_n(&packet->published, delta_ns(), __ATOMIC_RELEASE);
}

static bool effect_projectable(EffectEntry entry) {
    return effect_root_bit(entry.root) >= 0 && (entry.kind == 0 || entry.kind == 2);
}

static void effect_message(const char *state, int64_t callee, int64_t rows, int64_t original) {
    char line[256];
    const int length = snprintf(line, sizeof line, "LIVE_ENGINE_LANE_EFFECT_%s %" PRId64
                                " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                                state, effect_focus, callee, rows, original);
    SPARSE_REQUIRE(length > 0 && (size_t)length < sizeof line &&
                   write(STDERR_FILENO, line, (size_t)length) == length);
}

static size_t effect_project(GRef p, GRef c, int64_t callee, g_t161 result[EFFECT_MAX]) {
    if (!engine_side || effect_focus < 0 || effect_mode < EFFECT_FROZEN || !effect_receipts) return 0;
    const int slot = effect_slot(callee);
    if (slot < 0) return 0;
    const EffectReceipt *packet = &effect_receipts[slot];
    if (!__atomic_load_n(&packet->published, __ATOMIC_ACQUIRE)) {
        if (effect_report) effect_message("PENDING", callee, 0, 0);
        return 0;
    }
    EffectEntry input[EFFECT_MAX];
    const int64_t before = effect_read_list(p, c, callee, input);
    if (packet->count <= 0 || before <= 0) return 0;
    int64_t at = 0;
    for (int64_t i = 0; i < packet->count; ++i) {
        EffectEntry row = packet->entries[i];
        if (!effect_projectable(row)) {
            while (at < before && effect_projectable(input[at])) ++at;
            if (at >= before || row.root != input[at].root || row.kind != input[at].kind) {
                if (effect_report) effect_message("GUARD", callee, i, at);
                return 0;
            }
            row = input[at++];
        }
        result[i] = (g_t161){callee, row.root, row.kind, i + 1};
    }
    while (at < before && effect_projectable(input[at])) ++at;
    if (at != before) {
        if (effect_report) effect_message("GUARD", callee, packet->count, at);
        return 0;
    }
    if (effect_report) effect_message("APPLIED", callee, packet->count, before);
    return (size_t)packet->count;
}

static void effect_overlay_cursor(int64_t *head, int64_t *end) {
    if (effect_call && effect_call->overlay) {
        *head = 0;
        *end = (int64_t)effect_call->overlay_count;
    }
}

static const g_t161 *effect_overlay_row(int64_t id) {
    return effect_call && effect_call->overlay ? &effect_call->overlay[id] : NULL;
}
