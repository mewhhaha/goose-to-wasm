#!/usr/bin/env python3
"""Pair whole matching allocation trees for the measured sort instance."""
import sys
from pathlib import Path


source, output = map(Path, sys.argv[1:])
text = source.read_text()
anchor = "static void compose_prepare_instances(GRef p, GRef c) {"
assert text.count(anchor) == 1
text = text.replace(anchor, r'''static bool same_owner_structure(const OwnedTape *w, int wi, const OwnedTape *p, int pi,
                                 const OwnedEvent *base_w, const OwnedEvent *base_p) {
    const OwnedEvent *a = &w->events[wi], *b = &p->events[pi];
    if (a->category != b->category) return false;
    int64_t local = a->function;
    if (local >= base_w->begin[O_NODES] && local < base_w->end[O_NODES]) {
        if (local - base_w->begin[O_NODES] != b->function - base_p->begin[O_NODES])
            return false;
    } else if (!known_id_equal(O_NODES, local, b->function)) return false;
    int32_t x = a->first, y = b->first;
    while (x >= 0 && y >= 0) {
        if (!same_owner_structure(w, x, p, y, base_w, base_p)) return false;
        x = w->events[x].next;
        y = p->events[y].next;
    }
    return x < 0 && y < 0;
}

static bool same_allocation_shape(const OwnedTape *w, int wi, const OwnedTape *p, int pi,
                                  int64_t start_w, int64_t start_p, int domain) {
    const OwnedEvent *a = &w->events[wi], *b = &p->events[pi];
    if (a->begin[domain] - start_w != b->begin[domain] - start_p ||
        a->end[domain] - start_w != b->end[domain] - start_p) return false;
    int32_t x = a->first, y = b->first;
    while (x >= 0 && y >= 0) {
        if (!same_allocation_shape(w, x, p, y, start_w, start_p, domain)) return false;
        x = w->events[x].next;
        y = p->events[y].next;
    }
    return x < 0 && y < 0;
}

static void compose_sort_allocations(GRef p, GRef c, int64_t worker, int64_t prior) {
    // Limit this hypothesis to the already matched sort instance in frozen Blot2.
    const OwnedTape *w = &owned->side[WORKER], *o = &owned->side[PREDECESSOR];
    int32_t wi = captured_event(w, worker, 3), pi = captured_event(o, prior, 3);
    if (wi < 0 || pi < 0) return;
    const OwnedEvent *a = &w->events[wi], *b = &o->events[pi];
    if (!same_owner_structure(w, wi, o, pi, a, b)) {
        fprintf(stderr, "LIVE_PREP_SORT_STRUCTURE_REJECT %" PRId64 " %" PRId64 "\n",
                worker, prior);
        return;
    }
    for (int domain = 0; domain < O_COUNT; domain++) {
        OwnedMap *map = &native_maps[domain];
        int64_t lo = a->begin[domain], hi = a->end[domain];
        int64_t first = b->begin[domain], end = b->end[domain];
        if (!map->alias || hi <= lo || lo < map->first || hi > map->wlen ||
            first < map->first || end > map->plen ||
            !same_allocation_shape(w, wi, o, pi, lo, first, domain))
            continue;
        OwnerSpan x = {.at = lo, .end = hi, .child = -1, .valid = true};
        OwnerSpan y = {.at = first, .end = end, .child = -1, .valid = true};
        bool *used = live_prior_usage(map);
        bool paired = assign_span(map, used, x, y, hi - lo, false);
        if (paired)
            SPARSE_REQUIRE(assign_span(map, used, x, y, hi - lo, true));
        else {
            for (int64_t j = lo; j < hi; j++) {
                int64_t alias = map->alias[j - map->first], expected = first + j - lo;
                if (alias == expected || (alias < 0 && !used[expected - map->first]))
                    continue;
                fprintf(stderr, "LIVE_PREP_SORT_CONFLICT %d %" PRId64 " %" PRId64
                                " %" PRId64 "\n", domain, j, alias, expected);
                break;
            }
        }
        free(used);
        fprintf(stderr, "LIVE_PREP_SORT_DOMAIN %d %" PRId64 " %d\n",
                domain, hi - lo, paired);
    }
    (void)p;
    (void)c;
}

''' + anchor)
anchor = """    unsigned matched = 0, paired = 0;
    for (int64_t i = im->first; i < im->wlen; i++) {"""
assert text.count(anchor) == 1
text = text.replace(anchor, r'''    if (getenv("GOOSE_COMPOSE_SORT_TREE")) {
        for (int64_t i = im->first; i < im->wlen; i++) {
            int64_t j = im->alias[i - im->first];
            if (j < im->first) continue;
            const uint8_t *a = live_append(work, i), *b = owner_row(prior, j, 56);
            // Select the audited work/prior pair. Its template's local
            // declaration id depends on how its comparator was instantiated.
            if (i != 2053 || j != 1779) continue;
            fprintf(stderr, "LIVE_PREP_SORT_INPUT %" PRId64 " %" PRId64
                            " %" PRId64 " %" PRId64 " %d\n",
                    i, j, cell64(a, 0), cell64(b, 0),
                    same_prepare_bindings(work_bindings, prior_bindings, a, b));
            int64_t ws = cell64(a, 8), ps = cell64(b, 8);
            int64_t wf = cell64(live_append(work_symbols, ws), 16);
            int64_t pf = cell64(owner_row(prior_symbols, ps, 112), 16);
            fprintf(stderr, "LIVE_PREP_SORT_FUNCTIONS %" PRId64 " %" PRId64
                            " %d\n", wf, pf, known_id_equal(O_NODES, wf, pf));
            fprintf(stderr, "LIVE_PREP_SORT_ROOT %" PRId64 " %" PRId64
                            " %" PRId64 " %" PRId64 "\n", i, j, wf, pf);
            compose_sort_allocations(p, c, wf, pf);
        }
        free(nodes);
        free(symbols);
        free(specs);
        free(scopes);
        nodes = live_prior_usage(nm);
        symbols = live_prior_usage(sm);
        specs = live_prior_usage(im);
        scopes = live_prior_usage(sc);
    }
    unsigned matched = 0, paired = 0;
    for (int64_t i = im->first; i < im->wlen; i++) {''')
output.write_text(text)
