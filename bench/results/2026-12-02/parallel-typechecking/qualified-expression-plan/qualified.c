/* Private benchmark hook for the generated one-unit compiler. The model
   types and field numbers match the pinned selfhost sources. */
#include <stdbool.h>

typedef struct {
    int32_t namespace_plus_one, scope, scope_count, key;
    int32_t value, function, type;
} QualEntry;

typedef struct {
    g_t354 program;
    g_t1515 checker;
    const g_t16 *tokens;
    const g_t17 *nodes;
    const g_t21 *symbols;
    const g_t150 *scopes;
    size_t tokens_count;
    QualEntry *plan;
} QualWork;

enum { QUAL_GRANULE = 2048 };
static QualEntry *qual_plan;
static size_t qual_count, qual_hits, qual_misses, qual_ready;
static int qual_audit;
static uint64_t qual_prepare_ns;

static uint64_t qual_clock(void) {
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return (uint64_t)time.tv_sec * UINT64_C(1000000000) + (uint64_t)time.tv_nsec;
}

static void qual_range(int64_t base, const void *packet, int64_t first, int64_t last) {
    const QualWork *work = packet;
    size_t start = (size_t)first * QUAL_GRANULE;
    if (start < 2) start = 2;
    size_t end = (size_t)last * QUAL_GRANULE;
    if (end > work->tokens_count) end = work->tokens_count;
    for (size_t tail = start; tail < end; ++tail) {
        const g_t16 *token = &work->tokens[tail];
        if (token[-1].f7 != 15 || token->f7 != 1 || token[-2].f7 != 1 ||
            token->f6 != token[-2].f6 || token->f3 <= 0) continue;
        int64_t namespace = CALL_check_lookup_namespace(base, work->program, work->checker, (int64_t)tail - 2, 0);
        if (namespace < 0 || namespace >= INT32_MAX) continue;
        const int64_t decl = work->symbols[namespace].f2;
        if (decl < 0 || work->nodes[decl].f2 != 2) continue;
        const int64_t scope = work->nodes[decl].f12;
        if (scope < 0) continue;
        int64_t value = CALL_check_lookup_scope(base, work->program, work->checker, tail, scope, 0);
        value = CALL_check_global_value(base, work->program, value);
        const int64_t fn = CALL_check_lookup_scope(base, work->program, work->checker, tail, scope, 1);
        const int64_t type = CALL_check_lookup_scope(base, work->program, work->checker, tail, scope, 16);
        if (value >= INT32_MAX || fn >= INT32_MAX || type >= INT32_MAX) continue;
        work->plan[tail] = (QualEntry){
            (int32_t)namespace + 1, (int32_t)scope, work->scopes[scope].f7, token->f3,
            (int32_t)value, (int32_t)fn, (int32_t)type
        };
    }
}

static void qual_prepare(int64_t base, g_t354 p, g_t1515 c) {
    const char *mode = getenv("GOOSE_QUALIFIED_PLAN");
    if (!mode || (strcmp(mode, "parallel") && strcmp(mode, "serial") && strcmp(mode, "audit"))) return;
    const g_t29 *program = (const g_t29 *)g_ptr(p);
    const GArray *tokens = (const GArray *)g_ptr(program->f3);
    if (tokens->len < 32768 || (uint64_t)tokens->len > SIZE_MAX / sizeof *qual_plan) return;
    const g_t180 *checker = (const g_t180 *)g_ptr(c);
    uint64_t started = qual_clock();
    qual_plan = calloc((size_t)tokens->len, sizeof *qual_plan);
    if (!qual_plan) return;
    qual_count = (size_t)tokens->len;
    const QualWork work = {
        p, c, (const g_t16 *)tokens->data,
        (const g_t17 *)((const GArray *)g_ptr(program->f4))->data,
        (const g_t21 *)((const GArray *)g_ptr(program->f11))->data,
        (const g_t150 *)((const GArray *)g_ptr(checker->f11))->data,
        qual_count, qual_plan
    };
    int64_t jobs = !strcmp(mode, "serial") ? 1 : program->f26;
    int64_t chunks = (tokens->len + QUAL_GRANULE - 1) / QUAL_GRANULE;
    if (!g_cpool_run(jobs, chunks, base, qual_range, &work)) qual_range(base, &work, 0, chunks);
    qual_audit = !strcmp(mode, "audit");
    qual_prepare_ns = qual_clock() - started;
    if (qual_audit) {
        for (size_t t = 0; t < qual_count; ++t) qual_ready += qual_plan[t].namespace_plus_one != 0;
    }
}

static inline bool qual_use(int64_t base, g_t354 p, g_t1515 c, g_t316 n, int64_t head,
                            int64_t namespace, int64_t role, int64_t *result) {
    const g_t17 *node = (const g_t17 *)g_ptr(n);
    int64_t tail = node->f3;
    if (tail != head + 2 || tail < 0 || (uint64_t)tail >= qual_count || namespace < 0 ||
        (role != 0 && role != 1 && role != 16)) return false;
    const QualEntry *entry = &qual_plan[tail];
    if (entry->namespace_plus_one != namespace + 1) {
        if (qual_audit) ++qual_misses;
        return false;
    }
    const g_t29 *program = (const g_t29 *)g_ptr(p);
    const g_t180 *checker = (const g_t180 *)g_ptr(c);
    const g_t16 *tokens = (const g_t16 *)((const GArray *)g_ptr(program->f3))->data;
    const g_t150 *scopes = (const g_t150 *)((const GArray *)g_ptr(checker->f11))->data;
    const g_t21 *symbols = (const g_t21 *)((const GArray *)g_ptr(program->f11))->data;
    const g_t17 *nodes = (const g_t17 *)((const GArray *)g_ptr(program->f4))->data;
    const int64_t decl = symbols[namespace].f2;
    if (tokens[tail - 1].f7 != 15 || tokens[tail].f7 != 1 || tokens[tail].f3 != entry->key ||
        decl < 0 || nodes[decl].f2 != 2 || nodes[decl].f12 != entry->scope ||
        scopes[entry->scope].f7 != entry->scope_count) {
        if (qual_audit) ++qual_misses;
        return false;
    }
    *result = role == 0 ? entry->value : role == 1 ? entry->function : entry->type;
    if (qual_audit) {
        int64_t wanted = CALL_check_lookup_scope(base, p, c, tail, entry->scope, role);
        if (role == 0) wanted = CALL_check_global_value(base, p, wanted);
        if (*result != wanted) {
            fprintf(stderr, "QUAL_FAIL %lld %lld %lld %lld\n",
                    (long long)tail, (long long)role, (long long)*result, (long long)wanted);
            abort();
        }
        ++qual_hits;
    }
    return true;
}

static void qual_finish(void) {
    if (qual_audit) fprintf(stderr, "QUAL_PLAN %zu %zu %zu %zu %llu\n",
                            qual_count, qual_ready, qual_hits, qual_misses,
                            (unsigned long long)qual_prepare_ns);
    free(qual_plan);
    qual_plan = NULL;
    qual_count = qual_hits = qual_misses = qual_ready = 0;
    qual_audit = 0;
}
