#!/usr/bin/env python3
"""Match independently checked rows to the first worker's installed IDs."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static OwnedHandoff *stream_owners;', '''static OwnedHandoff *stream_owners, *first_accepted_owners;''')
replace('''static size_t match_events(OwnerPair *result) {
    OwnedChoice *w = calloc((size_t)owned->side[WORKER].count, sizeof *w);
    OwnedChoice *p = calloc((size_t)owned->side[PREDECESSOR].count, sizeof *p);
    assert(w && p);
    size_t wn = active_choices(&owned->side[WORKER], owned->base[O_NODES], w);
    size_t pn = active_choices(&owned->side[PREDECESSOR], owned->base[O_NODES], p);''',
'''static size_t match_tapes(OwnerPair *result, const OwnedTape *worker,
                          const OwnedTape *prior, int64_t base) {
    OwnedChoice *w = calloc((size_t)worker->count, sizeof *w);
    OwnedChoice *p = calloc((size_t)prior->count, sizeof *p);
    assert(w && p);
    size_t wn = active_choices(worker, base, w);
    size_t pn = active_choices(prior, base, p);''')
replace('    if (stream_stage == 1 && stream_map[domain].alias) {', '''    if (!independent_complete && stream_stage == 1 && stream_map[domain].alias) {''')
replace('static OwnedMap alias_domain(int domain, const OwnerPair *pair, size_t n) {', '''static bool assign_composed_span(OwnedMap *out, bool *used, OwnerSpan current,
                                 OwnerSpan earlier, const OwnedMap *first,
                                 int64_t count, bool write) {
    int64_t a = 0, b = 0, c = 0, d = 0;
    for (int64_t i = 0; i < count; ++i) {
        if (a == b) assert(owner_span_next(&current, &a, &b));
        if (c == d) assert(owner_span_next(&earlier, &c, &d));
        int64_t local = a++ - out->first;
        int64_t target = first->alias[c++ - first->first];
        if (target < out->first || target >= out->plen) return false;
        if (out->alias[local] == target) continue;
        if (out->alias[local] >= 0 || used[target - out->first]) return false;
        if (write) {
            out->alias[local] = target;
            used[target - out->first] = true;
        }
    }
    return true;
}

static OwnedMap alias_domain(int domain, const OwnerPair *pair, size_t n,
                             const OwnerPair *first_pairs, size_t first_count) {''')
replace('''    free(used);
    return m;
}
static OwnedMap native_maps[O_COUNT];''', '''    if (first_count && carry_domain(domain)) {
        const OwnedMap *first = &stream_map[domain];
        const OwnedTape *earlier = &first_accepted_owners->side[WORKER];
        assert(first->alias && first->first == m.first);
        size_t rows = 0, events = 0;
        for (size_t i = 0; i < first_count; ++i) {
            OwnerSpan a = owner_span(w, first_pairs[i].worker, domain);
            OwnerSpan b = owner_span(earlier, first_pairs[i].prior, domain);
            int64_t len = span_length(a, m.first, m.wlen);
            if (len <= 0 || len != span_length(b, first->first, first->wlen))
                continue;
            if (assign_composed_span(&m, used, a, b, first, len, false)) {
                assert(assign_composed_span(&m, used, a, b, first, len, true));
                rows += (size_t)len;
                events++;
            }
        }
        fprintf(stderr, "LIVE_COMPOSED_IDS %d %zu %zu\\n", domain, events, rows);
    }
    free(used);
    return m;
}
static OwnedMap native_maps[O_COUNT];''')
replace('''    size_t count = match_events(pairs);
    uint64_t matched = delta_ns();
    open_checkpoint_map();
    for (int i = 0; i < O_COUNT; i++)
        native_maps[i] = alias_domain(i, pairs, count);''', '''    size_t count = match_tapes(pairs, &owned->side[WORKER],
                               &owned->side[PREDECESSOR], owned->base[O_NODES]);
    OwnerPair *first_pairs = NULL;
    size_t first_count = 0;
    if (first_accepted_owners) {
        first_pairs = malloc(((size_t)owned->side[WORKER].count + 1) * sizeof *first_pairs);
        assert(first_pairs);
        first_count = match_tapes(first_pairs, &owned->side[WORKER],
                                  &first_accepted_owners->side[WORKER], owned->base[O_NODES]);
        fprintf(stderr, "LIVE_COMPOSED_EVENTS %zu\\n", first_count);
    }
    uint64_t matched = delta_ns();
    open_checkpoint_map();
    for (int i = 0; i < O_COUNT; i++)
        native_maps[i] = alias_domain(i, pairs, count, first_pairs, first_count);
    free(first_pairs);''')
replace('        if (!independent_complete && carry_domain(domain)) {', '        if (carry_domain(domain)) {')
replace('''    if (install_mode != 2) look_print("SERIAL", &look_state.serial);
    native_owner_close();''', '''    if (install_mode != 2) look_print("SERIAL", &look_state.serial);
    if (independent_complete) {
        first_accepted_owners = owned;
        owned = NULL;
    }
    native_owner_close();''')
replace('static void stream_forget_map(void) {', '''static void stream_forget_map(void) {
    if (first_accepted_owners) {
        SPARSE_REQUIRE(munmap(first_accepted_owners, sizeof *first_accepted_owners) == 0);
        first_accepted_owners = NULL;
    }''')
args.output.write_text(s)
