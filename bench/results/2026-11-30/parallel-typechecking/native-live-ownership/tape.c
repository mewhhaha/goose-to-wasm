/* Per-branch allocation tapes are private to their writers until the join. */
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>

enum { OWN_EVENTS = 8192, OWN_DEPTH = 512, OWN_SITES = 65536 };
enum { WORKER, PREDECESSOR, SIDES };
typedef struct {
    int64_t category, function;
    int32_t first, last, next;
    int64_t begin[O_COUNT], end[O_COUNT];
} OwnedEvent;
typedef struct {
    int64_t node, original, target, token, frame, before, after;
    bool checked;
} OwnedSite;
typedef struct {
    OwnedEvent events[OWN_EVENTS];
    BodyKey keys[MAX_BODY_KEYS];
    int32_t stack[OWN_DEPTH];
    int32_t count, depth;
    int64_t lengths[O_COUNT];
    uint64_t finished_at, keys_ns;
    size_t key_count;
} OwnedTape;
typedef struct {
    OwnedTape side[SIDES];
    OwnedSite site[OWN_SITES];
    size_t sites;
    int64_t base[O_COUNT];
} OwnedHandoff;

static OwnedHandoff *owned;
static int owned_fd[2], owned_side = -1;
static uint64_t owned_start;

static OwnerRows owner_table(GRef p, GRef c, int table) {
    return owner_rows(delta_ref(g_address(p), g_address(c), (size_t)table));
}
static void owner_lengths(GRef p, GRef c, int64_t *out) {
    for (int i = 0; i < O_COUNT; i++) {
        if (i == O_FLOW)
            out[i] = OWN_FLOW_CLOCK((DeltaChecker *)g_address(c)) + 1;
        else
            out[i] = owner_table(p, c, own_table[i]).len;
    }
}
static void native_owner_open(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_OWNERSHIP"))
        return;
    assert(!owned);
    owned = mmap(NULL, sizeof *owned, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    assert(owned != MAP_FAILED && pipe(owned_fd) == 0);
    owned_start = delta_ns();
    owner_lengths(p, c, owned->base);
}

static void native_owner_stage(int side) {
    if (!owned)
        return;
    owned_side = side;
    close(owned_fd[side == WORKER ? 0 : 1]);
}
static void native_owner_event(int64_t tag, int64_t fn, const int64_t *lengths) {
    assert(owned_side == WORKER || owned_side == PREDECESSOR);
    OwnedTape *out = &owned->side[owned_side];
    OwnedEvent *entries = out->events;
    if (tag & 1) {
        assert(out->count < OWN_EVENTS && out->depth < OWN_DEPTH);
        int32_t idx = out->count++;
        entries[idx] =
            (OwnedEvent){.category = tag, .function = fn, .first = -1, .last = -1, .next = -1};
        memcpy(entries[idx].begin, lengths, sizeof entries[idx].begin);
        if (out->depth) {
            OwnedEvent *p = &entries[out->stack[out->depth - 1]];
            if (p->last >= 0)
                entries[p->last].next = idx;
            else
                p->first = idx;
            p->last = idx;
        }
        out->stack[out->depth++] = idx;
    } else {
        assert(out->depth > 0);
        OwnedEvent *event = &entries[out->stack[--out->depth]];
        assert(tag == event->category + 1);
        if (tag == 2 || tag == 10 || tag == 12)
            assert(event->function == fn);
        else
            event->function = fn;
        memcpy(event->end, lengths, sizeof event->end);
    }
}
static void native_owner_site(int64_t node, int64_t original, int64_t target, int64_t token,
                              int64_t frame, int64_t before, int64_t after, bool checked) {
    if (owned_side != WORKER)
        return;
    assert(owned->sites < OWN_SITES);
    owned->site[owned->sites++] =
        (OwnedSite){node, original, target, token, frame, before, after, checked};
}
static void native_owner_finish(GRef p, GRef c, int side) {
    OwnedTape *t = &owned->side[side];
    assert(t->depth == 0);
    uint64_t then = delta_ns();
    owner_lengths(p, c, t->lengths);
    OwnerView state = {
        owner_table(p, c, own_table[O_NODES]),    owner_table(p, c, own_table[O_TYPES]),
        owner_table(p, c, own_table[O_SYMBOLS]),  owner_table(p, c, own_table[O_SPECS]),
        owner_table(p, c, own_table[O_BINDINGS]), owner_table(p, c, own_table[O_OPERATIONS])};
    t->key_count = owner_keys(&state, owned->base, t->keys);
    t->finished_at = delta_ns();
    t->keys_ns = t->finished_at - then;
    if (side == WORKER) {
        char marker = 'W';
        assert(write(owned_fd[1], &marker, 1) == 1);
        close(owned_fd[1]);
    }
}
typedef struct {
    int64_t category, stable;
    const OwnerKey *key;
    int32_t event;
} OwnedChoice;
typedef struct {
    int32_t worker, prior;
} OwnerPair;
static int cmp_i64(int64_t x, int64_t y) { return x < y ? -1 : x > y; }
static int choice_compare(const void *x, const void *y) {
    const OwnedChoice *a = x, *b = y;
    int by_category = cmp_i64(a->category, b->category);
    if (by_category)
        return by_category;
    if (!a->key && !b->key)
        return cmp_i64(a->stable, b->stable);
    if (!a->key || !b->key)
        return a->key ? 1 : -1;
    size_t shared = a->key->count < b->key->count ? a->key->count : b->key->count;
    for (size_t i = 0; i < shared; i++) {
        int v = cmp_i64(a->key->word[i], b->key->word[i]);
        if (v)
            return v;
    }
    return cmp_i64(a->key->count, b->key->count);
}
static size_t active_choices(const OwnedTape *t, int64_t nodes, OwnedChoice *out) {
    size_t n = 0;
    for (int i = 0; i < t->count; i++) {
        const OwnedEvent *e = &t->events[i];
        bool stable = e->function < nodes;
        const OwnerKey *key = stable ? NULL : find_owner_key(t->keys, t->key_count, e->function);
        if (stable || key)
            out[n++] = (OwnedChoice){e->category, e->function, key, i};
    }
    qsort(out, n, sizeof *out, choice_compare);
    return n;
}
static size_t match_events(OwnerPair *result) {
    OwnedChoice *w = calloc((size_t)owned->side[WORKER].count, sizeof *w);
    OwnedChoice *p = calloc((size_t)owned->side[PREDECESSOR].count, sizeof *p);
    assert(w && p);
    size_t wn = active_choices(&owned->side[WORKER], owned->base[O_NODES], w);
    size_t pn = active_choices(&owned->side[PREDECESSOR], owned->base[O_NODES], p);
    size_t i = 0, j = 0, size = 0;
    while (i < wn && j < pn) {
        int relative = choice_compare(w + i, p + j);
        if (relative < 0) {
            i++;
            continue;
        }
        if (relative > 0) {
            j++;
            continue;
        }
        size_t i0 = i++, j0 = j++;
        while (i < wn && !choice_compare(w + i0, w + i))
            i++;
        while (j < pn && !choice_compare(p + j0, p + j))
            j++;
        if (i == i0 + 1 && j == j0 + 1)
            result[size++] = (OwnerPair){w[i0].event, p[j0].event};
    }
    free(w);
    free(p);
    return size;
}

typedef struct {
    const OwnedEvent *events;
    int64_t at, end;
    int32_t child;
    int domain;
    bool valid;
} OwnerSpan;
static OwnerSpan owner_span(const OwnedTape *t, int32_t idx, int domain) {
    const OwnedEvent *e = &t->events[idx];
    return (OwnerSpan){t->events, e->begin[domain], e->end[domain], e->first, domain, true};
}
static bool owner_span_next(OwnerSpan *s, int64_t *lo, int64_t *hi) {
    while (s->valid) {
        *lo = s->at;
        if (s->child >= 0) {
            const OwnedEvent *c = &s->events[s->child];
            *hi = c->begin[s->domain];
            s->at = c->end[s->domain];
            s->child = c->next;
        } else {
            *hi = s->end;
            s->valid = false;
        }
        if (*lo > *hi)
            return false;
        if (*lo < *hi)
            return true;
    }
    return false;
}
static int64_t span_length(OwnerSpan s, int64_t first, int64_t limit) {
    int64_t lo = 0, hi = 0, n = 0, last = first;
    while (owner_span_next(&s, &lo, &hi)) {
        if (lo < last || hi > limit)
            return -1;
        n += hi - lo;
        last = hi;
    }
    return s.valid || lo > hi ? -1 : n;
}
typedef struct {
    int64_t first, wlen, plen;
    int64_t *alias;
} OwnedMap;

static bool assign_span(OwnedMap *m, bool *used, OwnerSpan w, OwnerSpan p, int64_t n, bool write) {
    int64_t a = 0, b = 0, c = 0, d = 0;
    for (int64_t i = 0; i < n; i++) {
        if (a == b)
            assert(owner_span_next(&w, &a, &b));
        if (c == d)
            assert(owner_span_next(&p, &c, &d));
        int64_t local = a++ - m->first, prior = c++ - m->first;
        if (m->alias[local] >= 0 || used[prior])
            return false;
        if (write) {
            m->alias[local] = prior + m->first;
            used[prior] = true;
        }
    }
    return true;
}
static OwnedMap alias_domain(int domain, const OwnerPair *pair, size_t n) {
    const OwnedTape *w = &owned->side[WORKER], *p = &owned->side[PREDECESSOR];
    OwnedMap m = {owned->base[domain], w->lengths[domain], p->lengths[domain], NULL};
    assert(m.first <= m.wlen && m.first <= m.plen);
    size_t left = (size_t)(m.wlen - m.first), right = (size_t)(m.plen - m.first);
    m.alias = malloc((left + 1) * sizeof *m.alias);
    assert(m.alias);
    memset(m.alias, 0xff, left * sizeof *m.alias);
    bool *used = calloc(right + 1, sizeof *used);
    assert(used);
    for (size_t i = 0; i < n; i++) {
        OwnerSpan a = owner_span(w, pair[i].worker, domain);
        OwnerSpan b = owner_span(p, pair[i].prior, domain);
        int64_t len = span_length(a, m.first, m.wlen);
        if (len <= 0 || len != span_length(b, m.first, m.plen))
            continue;
        if (assign_span(&m, used, a, b, len, false))
            assert(assign_span(&m, used, a, b, len, true));
    }
    free(used);
    return m;
}
static void report_alias(int domain, OwnedMap *m) {
    uint64_t h = UINT64_C(1469598103934665603);
    size_t n = 0;
    for (int64_t i = 0; i < m->wlen - m->first; i++) {
        int64_t alias = m->alias[i];
        if (alias < 0)
            continue;
        h = (h ^ (uint64_t)(i + m->first)) * UINT64_C(1099511628211);
        h = (h ^ (uint64_t)alias) * UINT64_C(1099511628211);
        n++;
    }
    fprintf(stderr, "NATIVE_ALIAS %d %zu %016" PRIx64 "\n", domain, n, h);
    free(m->alias);
}
static void native_owner_demand(GRef p, GRef c) {
    if (!owned)
        return;
    uint64_t arrival = delta_ns();
    native_owner_finish(p, c, PREDECESSOR);
    char marker = 0;
    ssize_t n;
    do {
        n = read(owned_fd[0], &marker, 1);
    } while (n < 0 && errno == EINTR);
    close(owned_fd[0]);
    assert(n == 1 && marker == 'W');
    uint64_t ready = delta_ns();
    OwnerPair *pairs = malloc(((size_t)owned->side[WORKER].count + 1) * sizeof *pairs);
    assert(pairs);
    size_t count = match_events(pairs);
    uint64_t matched = delta_ns();
    OwnedMap maps[O_COUNT];
    for (int i = 0; i < O_COUNT; i++)
        maps[i] = alias_domain(i, pairs, count);
    uint64_t packed = delta_ns();
    const OwnedTape *worker = &owned->side[WORKER], *prior = &owned->side[PREDECESSOR];
    fprintf(stderr,
            "NATIVE_OWNERSHIP %zu %d %d %zu %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64
            " %" PRId64 " %" PRIu64 "\n",
            count, worker->count, prior->count, owned->sites, worker->keys_ns, prior->keys_ns,
            matched - ready, packed - matched, (int64_t)worker->finished_at - (int64_t)arrival,
            arrival - owned_start);
    for (int i = 0; i < O_COUNT; i++)
        report_alias(i, &maps[i]);
    free(pairs);
    owned_side = -1;
}
static void native_owner_close(void) {
    if (owned)
        munmap(owned, sizeof *owned);
    owned = NULL;
}
