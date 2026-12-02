/* Hold one result per name in a prepared declaration scope, shared by
   multiple source occurrences and by clones produced during checking. */
typedef struct {
    uint64_t key;
    int32_t scope_count, value, function, type;
} CompactEntry;

typedef struct {
    QualWork context;
    size_t symbols_count;
} CompactWork;

enum { COMPACT_GRANULE = 256 };
static CompactEntry *compact_table;
static int32_t *compact_heads;
static size_t compact_mask, compact_head_count, compact_hits, compact_entries;
static bool compact_audit, compact_local_namespace, compact_root_namespace_changed;
static int32_t compact_root_count;
static uint64_t compact_prepare_ns;
static size_t compact_scope_checks, compact_shadowed, compact_new_root_members;

static size_t compact_bucket(uint64_t key) {
    uint64_t hash = (key ^ (key >> 31)) * UINT64_C(0x9e3779b97f4a7c15);
    return (hash ^ (hash >> 32)) & compact_mask;
}

static void compact_range(int64_t base, const void *packet, int64_t first, int64_t last) {
    const CompactWork *work = packet;
    const QualWork *ctx = &work->context;
    size_t end = (size_t)last * COMPACT_GRANULE;
    if (end > work->symbols_count) end = work->symbols_count;
    for (size_t index = (size_t)first * COMPACT_GRANULE; index < end; ++index) {
        const g_t21 *symbol = &ctx->symbols[index];
        int64_t scope = symbol->f3, token = symbol->f0;
        if (scope <= 0 || ctx->scopes[scope].f3 < 0 ||
            token < 0 || (uint64_t)token >= ctx->tokens_count) continue;
        const g_t16 *name = &ctx->tokens[token];
        if (name->f7 != 1 || name->f3 <= 0) continue;
        int64_t head = CALL_check_lookup_scope(base, ctx->program, ctx->checker, token, scope, 0);
        if (head != (int64_t)index) continue;
        int64_t fn = CALL_check_lookup_scope(base, ctx->program, ctx->checker, token, scope, 1);
        int64_t type = CALL_check_lookup_scope(base, ctx->program, ctx->checker, token, scope, 16);
        uint64_t key = ((uint64_t)scope << 32) | (uint32_t)name->f3;
        size_t slot = compact_bucket(key);
        for (;;) {
            CompactEntry *row = &compact_table[slot];
            uint64_t empty = 0;
            if (__atomic_compare_exchange_n(&row->key, &empty, key, false, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
                row->scope_count = ctx->scopes[scope].f7;
                row->value = (int32_t)CALL_check_global_value(base, ctx->program, head);
                row->function = (int32_t)fn;
                row->type = (int32_t)type;
                break;
            }
            if (empty == key) break;
            slot = (slot + 1) & compact_mask;
        }
    }
}

static void compact_prepare(int64_t base, g_t354 p, g_t1515 c) {
    const char *mode = getenv("GOOSE_QUALIFIED_PLAN");
    if (!mode || (strcmp(mode, "compact") && strcmp(mode, "compact-audit") &&
                  strcmp(mode, "compact-serial"))) return;
    const g_t29 *program = (const g_t29 *)g_ptr(p);
    const GArray *tokens = (const GArray *)g_ptr(program->f3);
    const GArray *symbols = (const GArray *)g_ptr(program->f11);
    if (tokens->len < 32768 || tokens->len >= INT32_MAX || symbols->len >= INT32_MAX) return;
    const g_t180 *checker = (const g_t180 *)g_ptr(c);
    const GArray *scopes = (const GArray *)g_ptr(checker->f11);
    const GArray *nodes = (const GArray *)g_ptr(program->f4);
    const uint64_t started = qual_clock();
    size_t capacity = 1;
    while (capacity < (size_t)symbols->len * 2) capacity *= 2;
    compact_table = calloc(capacity, sizeof *compact_table);
    compact_heads = calloc((size_t)tokens->len + 1, sizeof *compact_heads);
    if (!compact_table || !compact_heads) {
        free(compact_table);
        free(compact_heads);
        compact_table = NULL;
        compact_heads = NULL;
        return;
    }
    compact_mask = capacity - 1;
    compact_head_count = (size_t)tokens->len + 1;
    const CompactWork work = {
        {p, c, (const g_t16 *)tokens->data, (const g_t17 *)nodes->data,
         (const g_t21 *)symbols->data, (const g_t150 *)scopes->data,
         (size_t)tokens->len, NULL},
        (size_t)symbols->len
    };
    const QualWork *ctx = &work.context;
    compact_root_count = ctx->scopes[0].f7;
    for (int64_t scope = 1; scope < scopes->len; ++scope) {
        if (ctx->scopes[scope].f9) compact_local_namespace = true;
        int64_t decl = ctx->scopes[scope].f3;
        if (decl < 0) continue;
        int64_t token = ctx->nodes[decl].f3;
        if (token < 0 || token >= tokens->len || ctx->tokens[token].f7 != 1) continue;
        int64_t key = ctx->tokens[token].f3;
        if (key <= 0 || (uint64_t)key >= compact_head_count) continue;
        int64_t symbol = CALL_check_lookup_namespace(base, p, c, token, 0);
        if (symbol >= 0 && ctx->symbols[symbol].f2 == decl)
            compact_heads[key] = (int32_t)scope;
    }
    int64_t jobs = !strcmp(mode, "compact-serial") ? 1 : program->f26;
    int64_t chunks = (symbols->len + COMPACT_GRANULE - 1) / COMPACT_GRANULE;
    if (!g_cpool_run(jobs, chunks, base, compact_range, &work)) compact_range(base, &work, 0, chunks);
    compact_audit = !strcmp(mode, "compact-audit");
    compact_prepare_ns = qual_clock() - started;
    if (compact_audit) {
        for (size_t slot = 0; slot < capacity; ++slot) compact_entries += compact_table[slot].key != 0;
    }
}

static inline bool compact_use(int64_t base, g_t354 p, g_t1515 c, g_t316 n, int64_t head,
                               int64_t caller_scope, int64_t role, int64_t *result) {
    if (compact_root_namespace_changed || (role != 0 && role != 1 && role != 16)) return false;
    const g_t17 *node = (const g_t17 *)g_ptr(n);
    int64_t tail = node->f3;
    if (head < 0 || tail != head + 2) return false;
    const g_t29 *program = (const g_t29 *)g_ptr(p);
    const GArray *tokens = (const GArray *)g_ptr(program->f3);
    if (tail >= tokens->len) return false;
    const g_t16 *names = (const g_t16 *)tokens->data;
    if (names[head].f7 != 1 || names[head + 1].f7 != 15 || names[tail].f7 != 1) return false;
    int64_t head_key = names[head].f3, tail_key = names[tail].f3;
    if (head_key <= 0 || (uint64_t)head_key >= compact_head_count || tail_key <= 0) return false;
    int32_t scope = compact_heads[head_key];
    if (!scope) return false;
    uint64_t key = ((uint64_t)scope << 32) | (uint32_t)tail_key;
    size_t slot = compact_bucket(key);
    while (compact_table[slot].key != key) {
        if (!compact_table[slot].key) return false;
        slot = (slot + 1) & compact_mask;
    }
    const CompactEntry *entry = &compact_table[slot];
    const g_t180 *checker = (const g_t180 *)g_ptr(c);
    const GArray *scope_rows = (const GArray *)g_ptr(checker->f11);
    const g_t150 *scopes = (const g_t150 *)scope_rows->data;
    if (scopes[scope].f7 != entry->scope_count) return false;
    if (compact_local_namespace) {
        int64_t current = caller_scope;
        while (current > 0) {
            if (current >= scope_rows->len) return false;
            if (scopes[current].f9) {
                if (compact_audit) ++compact_scope_checks;
                int64_t selected = CALL_check_lookup_namespace(base, p, c, head, caller_scope);
                const g_t21 *symbols = (const g_t21 *)((const GArray *)g_ptr(program->f11))->data;
                const g_t17 *nodes = (const g_t17 *)((const GArray *)g_ptr(program->f4))->data;
                if (selected < 0 || nodes[symbols[selected].f2].f12 != scope) {
                    if (compact_audit) ++compact_shadowed;
                    return false;
                }
                break;
            }
            current = scopes[current].f0;
        }
    }
    *result = role == 0 ? entry->value : role == 1 ? entry->function : entry->type;
    if (compact_audit) {
        int64_t namespace = CALL_check_lookup_namespace(base, p, c, head, caller_scope);
        const g_t21 *symbols = (const g_t21 *)((const GArray *)g_ptr(program->f11))->data;
        const g_t17 *nodes = (const g_t17 *)((const GArray *)g_ptr(program->f4))->data;
        int64_t resolved_scope = namespace < 0 ? -1 : nodes[symbols[namespace].f2].f12;
        int64_t wanted = CALL_check_lookup_scope(base, p, c, tail, resolved_scope, role);
        if (role == 0) wanted = CALL_check_global_value(base, p, wanted);
        if (resolved_scope != scope || wanted != *result) {
            fprintf(stderr, "QUAL_FAIL compact %lld %lld %lld %lld\n",
                    (long long)tail, (long long)role, (long long)*result, (long long)wanted);
            abort();
        }
        ++compact_hits;
        compact_new_root_members += scopes[0].f7 != compact_root_count;
    }
    return true;
}

static void compact_finish(void) {
    if (compact_audit)
        fprintf(stderr, "QUAL_PLAN %zu %zu %zu %zu %llu %zu %zu\n", compact_head_count - 1, compact_entries,
                compact_hits, compact_shadowed, (unsigned long long)compact_prepare_ns,
                compact_scope_checks, compact_new_root_members);
    free(compact_table);
    free(compact_heads);
    compact_table = NULL;
    compact_heads = NULL;
    compact_hits = compact_entries = 0;
    compact_scope_checks = compact_shadowed = compact_new_root_members = 0;
    compact_audit = compact_local_namespace = compact_root_namespace_changed = false;
}
