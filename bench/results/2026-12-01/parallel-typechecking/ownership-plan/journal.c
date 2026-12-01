/* Capture ownership spans at the third check while retaining the two earlier
   publications. The proposed IDs must be fixed before the ordered check. */
typedef struct {
    OwnedTape branch, intervening;
    int64_t common[O_COUNT];
    sem_t ready;
} BuildJournal;

static BuildJournal *build_journal;
static OwnedMap build_first_maps[O_COUNT];
static bool build_journal_requested;

static void create_build_journal(void) {
    build_journal_requested = getenv("GOOSE_NATIVE_BUILD_OWNERSHIP") != NULL;
    if (!build_journal_requested) return;
    build_journal = mmap(NULL, sizeof *build_journal, PROT_READ | PROT_WRITE,
                         MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(build_journal != MAP_FAILED && sem_init(&build_journal->ready, 1, 0) == 0);
    SPARSE_REQUIRE(owned);
    memcpy(build_journal->common, owned->base, sizeof build_journal->common);
}

static void begin_build_journal(GRef p, GRef c, bool worker) {
    if (!build_journal) return;
    build_record_tape = worker ? &build_journal->branch : &build_journal->intervening;
    build_record_invalid = false;
    for (int i = 0; i < O_COUNT; ++i) {
        owner_cursors[i] = i == O_FLOW ?
            (const uint8_t *)&OWN_FLOW_CLOCK((DeltaChecker *)g_address(c)) :
            (const uint8_t *)g_address(delta_ref(g_address(p), g_address(c), own_table[i])) +
                offsetof(GArray, len);
    }
}

static void finish_build_journal(GRef p, GRef c) {
    if (!build_record_tape) return;
    OwnedTape *tape = build_record_tape;
    build_record_tape = NULL;
    if (build_record_invalid) {
        fprintf(stderr, "LIVE_BUILD_ALLOC_UNBALANCED %c %d %d\n",
                tape == &build_journal->branch ? 'W' : 'P', tape->count, tape->depth);
        return;
    }
    for (int32_t i = 0; i < tape->depth; ++i)
        tape->events[tape->stack[i]].category = -1;
    tape->depth = 0;
    owner_lengths(p, c, tape->lengths);
    const OwnerView view = {
        owner_table(p, c, T_P_nodes), owner_table(p, c, T_P_types), owner_table(p, c, T_P_symbols),
        owner_table(p, c, T_C_specializations), owner_table(p, c, T_C_bindings),
        owner_table(p, c, T_C_operation_functions), owner_table(p, c, T_P_node_extra_direct),
        owner_table(p, c, T_P_node_extras),
    };
    tape->key_count = owner_keys(&view, build_journal->common, tape->keys);
    tape->finished_at = delta_ns();
}

static bool wait_build_journal(void) {
    if (!build_journal) return false;
    struct timespec deadline;
    SPARSE_REQUIRE(clock_gettime(CLOCK_MONOTONIC, &deadline) == 0);
    deadline.tv_nsec += 50000000;
    if (deadline.tv_nsec >= 1000000000) {
        deadline.tv_nsec -= 1000000000;
        deadline.tv_sec++;
    }
    int status;
    do { status = sem_clockwait(&build_journal->ready, CLOCK_MONOTONIC, &deadline); }
    while (status < 0 && errno == EINTR);
    return status == 0 && __atomic_load_n(&build_packet->valid, __ATOMIC_ACQUIRE) == 1;
}

enum { BUILD_FIRST_WORKER, BUILD_COMPLETE_WORKER, BUILD_COORDINATOR };

static int64_t canonical_build_id(int source, int domain, int64_t id) {
    if (id < 0) return -1;
    if (source == BUILD_COORDINATOR) return id;
    if (source == BUILD_COMPLETE_WORKER) return build_prefix_id(domain, id);
    const OwnedMap *map = &build_first_maps[domain];
    if (!map->alias || id >= map->wlen) return -1;
    return id < map->first ? id : map->alias[id - map->first];
}

typedef struct {
    OwnedChoice choice;
    const OwnedTape *tape;
    int source;
} BuildChoice;

static int build_choice_compare(const void *left, const void *right) {
    const BuildChoice *a = left, *b = right;
    return choice_compare(&a->choice, &b->choice);
}

static size_t build_add_choices(BuildChoice *out, const OwnedTape *tape, int source, bool prospective) {
    size_t count = 0;
    for (int32_t i = 0; i < tape->count; ++i) {
        const OwnedEvent *event = &tape->events[i];
        if (event->category < 0 || event->category >= 100 || event->function < 0) continue;
        int64_t canonical = -1;
        if (!prospective || event->function < build_meta->cut[T_P_nodes])
            canonical = canonical_build_id(source, O_NODES, event->function);
        if (canonical >= 0)
            out[count++] = (BuildChoice){{event->category, canonical, NULL, i}, tape, source};
        // A prior body can also be found by a new worker specialization of
        // the same declaration. For the worker, prefer a known canonical ID.
        if (prospective && canonical >= 0) continue;
        const OwnerKey *key = find_owner_key(tape->keys, tape->key_count, event->function);
        if (key)
            out[count++] = (BuildChoice){{event->category, 0, key, i}, tape, source};
    }
    return count;
}

typedef struct {
    int64_t cut, prior, end, final;
    int64_t *forward;
    uint8_t *blocked;
    size_t duplicates, conflicts, spans;
} BuildAllocationMap;

static const int plan_domains[] = {O_NODES, O_TYPES, O_SYMBOLS, O_SCOPES, O_TOKENS, O_SPECS};
static BuildAllocationMap planned_ids[O_COUNT];
static bool allocation_plan_ready;

static void plan_build_span(int domain, const BuildChoice *worker, const BuildChoice *prior) {
    BuildAllocationMap *map = &planned_ids[domain];
    OwnerSpan a = owner_span(worker->tape, worker->choice.event, domain);
    OwnerSpan b = owner_span(prior->tape, prior->choice.event, domain);
    int64_t len = span_length(a, map->cut, map->end);
    // Force exactly the same exclusive span length before even examining IDs.
    if (len <= 0 || len != span_length(b, 0, prior->tape->lengths[domain])) return;
    int64_t low = 0, high = 0, prev = 0, stop = 0;
    for (int64_t i = 0; i < len; ++i) {
        if (low == high) SPARSE_REQUIRE(owner_span_next(&a, &low, &high));
        if (prev == stop) SPARSE_REQUIRE(owner_span_next(&b, &prev, &stop));
        const int64_t canonical = canonical_build_id(prior->source, domain, prev++);
        const int64_t local = low++ - map->cut;
        if (canonical < 0 || canonical >= map->prior || map->blocked[local]) continue;
        if (map->forward[local] >= 0 && map->forward[local] != canonical) {
            map->blocked[local] = 1;
            map->forward[local] = -1;
            map->conflicts++;
        } else map->forward[local] = canonical;
    }
    map->spans++;
}

static bool plan_build_ids(GRef p, GRef c) {
    if (!build_journal || !build_complete_owners || !build_initial_owners ||
        !build_journal->branch.finished_at || !build_journal->intervening.finished_at)
        return false;
    int64_t current[O_COUNT];
    owner_lengths(p, c, current);
    const OwnedTape *prior_tapes[] = {
        &build_initial_owners->side[WORKER], &build_initial_owners->side[PREDECESSOR],
        &build_complete_owners->side[WORKER], &build_complete_owners->side[PREDECESSOR],
        &build_journal->intervening,
    };
    const int prior_sources[] = {BUILD_FIRST_WORKER, BUILD_COORDINATOR, BUILD_COMPLETE_WORKER,
                                 BUILD_COORDINATOR, BUILD_COORDINATOR};
    size_t prior_slots = 0;
    for (size_t i = 0; i < DELTA_COUNT(prior_tapes); ++i) prior_slots += 2 * prior_tapes[i]->count;
    BuildChoice *prior = calloc(prior_slots + 1, sizeof *prior);
    BuildChoice *worker = calloc((size_t)build_journal->branch.count + 1, sizeof *worker);
    SPARSE_REQUIRE(prior && worker);
    size_t prior_count = 0;
    for (size_t i = 0; i < DELTA_COUNT(prior_tapes); ++i)
        prior_count += build_add_choices(prior + prior_count, prior_tapes[i], prior_sources[i], false);
    size_t worker_count = build_add_choices(worker, &build_journal->branch, BUILD_COMPLETE_WORKER, true);
    qsort(prior, prior_count, sizeof *prior, build_choice_compare);
    qsort(worker, worker_count, sizeof *worker, build_choice_compare);
    for (size_t i = 0; i < DELTA_COUNT(plan_domains); ++i) {
        int d = plan_domains[i];
        BuildAllocationMap *map = &planned_ids[d];
        map->cut = build_meta->cut[own_table[d]];
        map->end = build_journal->branch.lengths[d];
        map->prior = current[d];
        SPARSE_REQUIRE(map->end >= map->cut);
        const size_t count = (size_t)(map->end - map->cut);
        map->forward = malloc((count + 1) * sizeof *map->forward);
        map->blocked = calloc(count + 1, 1);
        SPARSE_REQUIRE(map->forward && map->blocked);
        memset(map->forward, 0xff, count * sizeof *map->forward);
    }
    size_t matched = 0;
    for (size_t w = 0, b = 0; w < worker_count && b < prior_count;) {
        const int cmp = build_choice_compare(&worker[w], &prior[b]);
        if (cmp < 0) { w++; continue; }
        if (cmp > 0) { b++; continue; }
        size_t next = w + 1;
        while (next < worker_count && build_choice_compare(&worker[w], &worker[next]) == 0) next++;
        size_t end = b + 1;
        while (end < prior_count && build_choice_compare(&prior[b], &prior[end]) == 0) end++;
        if (next == w + 1) {
            matched++;
            for (; b < end; ++b)
                for (size_t i = 0; i < DELTA_COUNT(plan_domains); ++i)
                    plan_build_span(plan_domains[i], &worker[w], &prior[b]);
        }
        w = next;
        b = end;
    }
    free(prior);
    free(worker);
    fprintf(stderr, "LIVE_BUILD_ALLOC_EVENTS %zu %zu %zu %d\n",
            worker_count, prior_count, matched, build_journal->intervening.count);
    for (size_t i = 0; i < DELTA_COUNT(plan_domains); ++i) {
        int d = plan_domains[i];
        BuildAllocationMap *map = &planned_ids[d];
        map->final = map->prior;
        for (int64_t at = map->cut; at < map->end; ++at) {
            int64_t *slot = &map->forward[at - map->cut];
            if (*slot < 0) *slot = map->final++;
            else map->duplicates++;
        }
        fprintf(stderr, "LIVE_BUILD_ALLOC_PLAN %d %" PRId64 " %" PRId64 " %zu %zu %zu\n",
                d, map->end - map->cut, map->final - map->prior,
                map->duplicates, map->conflicts, map->spans);
    }
    return true;
}

static void compare_allocation_plan(GRef p, GRef c) {
    if (!allocation_plan_ready) return;
    int64_t current[O_COUNT];
    owner_lengths(p, c, current);
    for (size_t i = 0; i < DELTA_COUNT(plan_domains); ++i) {
        int d = plan_domains[i];
        BuildAllocationMap *plan = &planned_ids[d];
        const BuildAppendIds *oracle = &build_append_ids[d];
        size_t equal = 0, wrong = 0;
        if (oracle->forward) {
            for (int64_t at = plan->cut; at < plan->end; ++at) {
                int64_t id = oracle->forward[at - oracle->cut];
                if (id < 0) continue;
                if (id == plan->forward[at - plan->cut]) equal++;
                else wrong++;
            }
        }
        int64_t actual = current[d] - plan->prior;
        fprintf(stderr, "LIVE_BUILD_ALLOC_PROOF %d %zu %zu %" PRId64 " %" PRId64 "\n",
                d, equal, wrong, plan->final - plan->prior, actual);
    }
}
