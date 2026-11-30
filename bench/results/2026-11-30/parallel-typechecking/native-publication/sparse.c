/* Linux scratch probe. Save original pages only on a worker's first write. */
#include <signal.h>

enum { SPARSE_CAP = 16 * 1024 * 1024, SPARSE_DIRTY = 32768, SPARSE_WIDTH = 512 };
enum { SPARSE_GUARD, SPARSE_ROWS, SPARSE_CACHE, SPARSE_TAIL };
static const uint8_t sparse_policy[DELTA_TABLES] = {
    [T_P_nodes]=1,[T_P_types]=1,[T_P_symbols]=1,[T_P_node_extras]=1,
    [T_C_scopes]=1,[T_C_syntax_nodes]=1,[T_C_bindings]=1,[T_C_specializations]=1,
    [T_C_variables]=1,[T_C_roots]=1,[T_C_return_roots]=1,[T_C_need_frames]=1,
    [T_C_need_edges]=1,[T_C_effects]=1,
    [T_C_variable_lookup]=1,[T_C_root_nodes]=1,[T_C_root_symbols]=1,
    [T_C_syntax_lookup]=1,[T_C_reparse_body_tok]=1,[T_C_node_nonnegative]=1,
    [T_C_environment_heads]=1,[T_C_effect_lists]=1,[T_C_return_root_lists]=1,
    [T_C_specialization_rows]=1,
    [T_P_node_extra_direct]=2,[T_P_node_extra_slots]=2,[T_P_type_buckets]=2,
    [T_P_type_links]=2,[T_C_spec_hash_table]=2,[T_C_effect_table]=2,
    [T_P_type_properties]=2,[T_P_type_scan_marks]=2,[T_P_enum_fixed_cache]=2,
    [T_C_checking]=3,[T_C_loop_stack]=3,[T_P_instantiation_stack]=3,
    [T_C_integer_work]=3,[T_C_binding_work]=3,[T_C_interval_work]=3,
};
typedef struct {
    GArray array;
    int64_t width, watch;
    uintptr_t first, limit;
    uint32_t *pages;
} SparseBefore;
typedef struct {
    int64_t worker_len, count, width;
    size_t mutations, appended;
} SparseDiff;
typedef struct {
    uint64_t launch, protection_start, work_start, work_end, pack_end, demand;
    int64_t edge[4];
    size_t bytes, dirty_pages, changed_rows, faults;
    int64_t aliases, shared_effects;
    DeltaProgram p;
    DeltaChecker c;
    SparseDiff tables[DELTA_TABLES];
    uint8_t data[SPARSE_CAP];
} SparseExchange;

static SparseBefore sparse_before[DELTA_TABLES];
static DeltaProgram sparse_p;
static DeltaChecker sparse_c;
static SparseExchange *native_shared;
static size_t native_page, native_granule;
static int native_signals[2];
static uint8_t *sparse_saved;
static volatile sig_atomic_t sparse_dirty, sparse_faults;
static struct sigaction sparse_previous;

static void sparse_fail(const char *message, int line) {
    fprintf(stderr, "NATIVE_PUBLICATION_ERROR %d %s\n", line, message);
    abort();
}
#define SPARSE_REQUIRE(c) do { if (!(c)) sparse_fail(#c, __LINE__); } while(0)

static GArray sparse_array(const DeltaProgram *p, const DeltaChecker *c, size_t id) {
    GArray array;
    memcpy(&array, g_address(delta_ref(p, c, id)), sizeof array);
    return array;
}

static void native_start(GRef p_ref, GRef c_ref) {
    if (!getenv("GOOSE_NATIVE_PUBLICATION")) return;
    DeltaProgram *p = (DeltaProgram *)g_address(p_ref);
    DeltaChecker *c = (DeltaChecker *)g_address(c_ref);
    native_shared = mmap(NULL, sizeof *native_shared, PROT_READ | PROT_WRITE,
                         MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(native_shared != MAP_FAILED);
    native_shared->launch = delta_ns();
    native_shared->edge[0] = -1;
    memcpy(&sparse_p, p, sizeof sparse_p);
    memcpy(&sparse_c, c, sizeof sparse_c);
    long page = sysconf(_SC_PAGESIZE);
    SPARSE_REQUIRE(page > 0 && (page & (page - 1)) == 0);
    native_page = (size_t)page;
    const char *grain = getenv("GOOSE_NATIVE_GRANULE");
    native_granule = grain ? (size_t)strtoul(grain, NULL, 10) : 1;
    SPARSE_REQUIRE(native_granule && native_granule <= 64 &&
                   (native_granule & (native_granule-1)) == 0);
    SPARSE_REQUIRE(pipe(native_signals) == 0);
    for (size_t i = 0; i < DELTA_TABLES; i++) {
        GArray a = sparse_array(p, c, i);
        SPARSE_REQUIRE(a.region && a.len >= 0 && !a.region->free_mode);
        SparseBefore meta = {.array = a, .width = a.region->width, .watch = a.len};
        if (sparse_policy[i] == SPARSE_CACHE) meta.watch = 0;
        if (i == T_C_checking) meta.watch = c->C_checking_count;
        if (i == T_C_loop_stack) meta.watch = c->C_loop_count;
        if (i == T_P_instantiation_stack) meta.watch = p->P_instantiation_depth;
        SPARSE_REQUIRE(meta.watch >= 0 && meta.watch <= a.len &&
                       (!a.len || (meta.width > 0 && meta.width <= SPARSE_WIDTH)));
        sparse_before[i] = meta;
    }
}

static void sparse_fault(int signal_number, siginfo_t *info, void *context) {
    uintptr_t address = (uintptr_t)info->si_addr;
    uintptr_t page = address & ~(native_page - 1);
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        SparseBefore *table = &sparse_before[i];
        if (page < table->first || page >= table->limit) continue;
        size_t index = (page - table->first) / native_page;
        if (table->pages[index] || sparse_dirty >= SPARSE_DIRTY) _exit(79);
        size_t first = index & ~(native_granule-1);
        size_t limit = first + native_granule;
        size_t table_pages = (table->limit - table->first) / native_page;
        if (limit > table_pages) limit = table_pages;
        if ((size_t)sparse_dirty + limit-first > SPARSE_DIRTY) _exit(79);
        for (size_t j=first; j<limit; ++j) if (table->pages[j]) _exit(79);
        uintptr_t address = table->first + first * native_page;
        size_t bytes = (limit-first) * native_page;
        /* Capture neighboring pages while they are still read-only. */
        memcpy(sparse_saved + (size_t)sparse_dirty * native_page,(void *)address,bytes);
        for (size_t j=first;j<limit;++j) table->pages[j]=(uint32_t)++sparse_dirty;
        sparse_faults++;
        if (mprotect((void *)address,bytes,PROT_READ | PROT_WRITE) != 0) _exit(80);
        return;
    }
    if ((sparse_previous.sa_flags & SA_SIGINFO) && sparse_previous.sa_sigaction) {
        sparse_previous.sa_sigaction(signal_number, info, context);
        return;
    }
    _exit(81);
}

static void native_track(void) {
    if (!native_shared) return;
    close(native_signals[0]);
    native_shared->protection_start = delta_ns();
    sparse_saved = mmap(NULL, SPARSE_DIRTY * native_page, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(sparse_saved != MAP_FAILED);
    const struct sigaction fault = {.sa_flags = SA_SIGINFO, .sa_sigaction = sparse_fault};
    SPARSE_REQUIRE(sigaction(SIGSEGV, &fault, &sparse_previous) == 0);
    for (size_t i = 0; i < DELTA_TABLES; i++) {
        SparseBefore *t = &sparse_before[i];
        if (!t->watch) continue;
        uintptr_t begin = (uintptr_t)t->array.data;
        uintptr_t end = begin + (size_t)t->watch * (size_t)t->width;
        t->first = begin & ~(native_page - 1);
        t->limit = (end + native_page - 1) & ~(native_page - 1);
        for (size_t prior = 0; prior < i; ++prior)
            SPARSE_REQUIRE(t->first >= sparse_before[prior].limit || t->limit <= sparse_before[prior].first);
        t->pages = calloc((t->limit - t->first) / native_page, sizeof *t->pages);
        SPARSE_REQUIRE(t->pages && mprotect((void *)t->first, t->limit - t->first, PROT_READ) == 0);
    }
}

static size_t sparse_copy(const void *data, size_t size) {
    SPARSE_REQUIRE(size <= sizeof native_shared->data - native_shared->bytes);
    size_t at = native_shared->bytes;
    if (size) memcpy(native_shared->data + at, data, size);
    native_shared->bytes += size;
    return at;
}

static void sparse_row(const SparseBefore *t, const uint8_t *row, uint8_t *before) {
    size_t width = (size_t)t->width;
    memcpy(before, row, width);
    size_t done = 0;
    while (done < width) {
        uintptr_t at = (uintptr_t)row + done;
        uintptr_t page = at & ~(native_page - 1);
        SPARSE_REQUIRE(page >= t->first && page < t->limit);
        size_t bytes = native_page - (at - page);
        if (bytes > width - done) bytes = width - done;
        uint32_t saved = t->pages[(page - t->first) / native_page];
        if (saved)
            memcpy(before + done, sparse_saved + (size_t)(saved - 1) * native_page + (at - page), bytes);
        done += bytes;
    }
}

static void native_finish(GRef p_ref, GRef c_ref) {
    if (!native_shared) return;
    native_shared->work_end = delta_ns();
    DeltaProgram *p = (DeltaProgram *)g_address(p_ref);
    DeltaChecker *c = (DeltaChecker *)g_address(c_ref);
    memcpy(&native_shared->p, p, sizeof *p);
    memcpy(&native_shared->c, c, sizeof *c);
    for (size_t i = 0; i < DELTA_TABLES; i++) {
        const SparseBefore *before = &sparse_before[i];
        GArray array = sparse_array(p, c, i);
        SparseDiff *diff = &native_shared->tables[i];
        int policy = sparse_policy[i];
        diff->worker_len = array.len;
        diff->width = array.region->width;
        if (policy == SPARSE_CACHE) continue;
        SPARSE_REQUIRE(array.len >= before->watch && (!before->watch ||
                       (array.data == before->array.data && before->width == diff->width)));
        if (policy == SPARSE_GUARD) SPARSE_REQUIRE(array.len == before->array.len);
        if (policy == SPARSE_ROWS) SPARSE_REQUIRE(array.len >= before->array.len);
        if (array.len) SPARSE_REQUIRE(diff->width > 0 && diff->width <= SPARSE_WIDTH);
        diff->mutations = native_shared->bytes;
        size_t next = 0;
        size_t width = (size_t)diff->width;
        for (uintptr_t page = before->first; page < before->limit; page += native_page) {
            if (!before->pages[(page - before->first) / native_page]) continue;
            uintptr_t begin = (uintptr_t)array.data;
            size_t first = page < begin ? 0 : (page - begin) / width;
            size_t last = (page + native_page - begin + width - 1) / width;
            if (last > (size_t)before->watch) last = (size_t)before->watch;
            if (first < next) first = next;
            for (size_t row = first; row < last; ++row) {
                const uint8_t *current = array.data + row * width;
                uint8_t original[SPARSE_WIDTH];
                sparse_row(before, current, original);
                if (memcmp(original, current, width) == 0) continue;
                if (policy != SPARSE_ROWS) {
                    fprintf(stderr, "NATIVE_UNEXPECTED_ROW %zu %zu\n", i, row);
                    abort();
                }
                SPARSE_REQUIRE(row <= UINT32_MAX);
                uint32_t index = (uint32_t)row;
                sparse_copy(&index, sizeof index);
                sparse_copy(original, width);
                sparse_copy(current, width);
                diff->count++;
                native_shared->changed_rows++;
            }
            next = last;
        }
        if (policy == SPARSE_ROWS) {
            diff->appended = native_shared->bytes;
            if (array.len > before->array.len)
                sparse_copy(array.data + (size_t)before->array.len * width,
                            (size_t)(array.len - before->array.len) * width);
        }
    }
    native_shared->dirty_pages = (size_t)sparse_dirty;
    native_shared->faults = (size_t)sparse_faults;
    native_shared->pack_end = delta_ns();
    uint8_t ready=1;
    if (write(native_signals[1], &ready, 1)!=1) _exit(82);
    close(native_signals[1]);
}

static void native_note_call(GRef p_ref, GRef c_ref, int64_t node, int64_t target) {
    if (!native_shared || !delta_child || native_shared->edge[0] >= 0) return;
    DeltaProgram *p = (DeltaProgram *)g_address(p_ref);
    DeltaChecker *c = (DeltaChecker *)g_address(c_ref);
    GArray a = sparse_array(p,c,T_P_nodes);
    g_t17 target_node, call;
    SPARSE_REQUIRE(target >= 0 && target < a.len && node >= 0 && node < a.len &&
                   a.region->width == sizeof target_node);
    memcpy(&target_node, a.data + (size_t)target * sizeof target_node, sizeof target_node);
    if (target_node.f3 != peer_exchange->token) return;
    memcpy(&call, a.data + (size_t)node * sizeof call, sizeof call);
    native_shared->edge[0] = sparse_array(p,c,T_C_need_edges).len;
    native_shared->edge[1] = target;
    native_shared->edge[2] = call.f3;
    native_shared->edge[3] = c->C_need_path;
}

static void native_detach(void) {
    if (native_shared) close(native_signals[1]);
}
static void native_ready(void) {
    uint8_t ready=0;
    ssize_t n;
    do { n=read(native_signals[0],&ready,1); } while(n<0 && errno==EINTR);
    close(native_signals[0]);
    SPARSE_REQUIRE(n==1 && ready==1);
}
static void native_close(void) {
    munmap(native_shared, sizeof *native_shared);
    native_shared = NULL;
}
