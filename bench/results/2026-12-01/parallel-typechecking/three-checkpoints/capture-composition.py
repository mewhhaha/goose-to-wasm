#!/usr/bin/env python3
"""Find the owner of a captured closure in the installed complete worker."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    count = source.count(needle)
    if count != 1:
        raise ValueError(f'expected one match, found {count}: {needle}')
    source = source.replace(needle, replacement)


replace('static void captured_owner_spans(', '''static int32_t installed_capture_event(const OwnedTape *tape, const OwnedMap *nodes,
                                       int64_t ordered, int category) {
    int32_t match = -1;
    for (int32_t i = 0; i < tape->count; ++i) {
        const OwnedEvent *event = &tape->events[i];
        if (event->category != category || event->function < 0 ||
            event->function >= nodes->wlen)
            continue;
        int64_t local = event->function;
        int64_t canonical = local < nodes->first ? local : nodes->alias[local - nodes->first];
        if (canonical != ordered) continue;
        if (match >= 0) return -1;
        match = i;
    }
    return match;
}

static void captured_owner_spans(''')
replace('''        int32_t pi = captured_event(p, ordered, categories[i]);
        if (wi < 0 || pi < 0) continue;
        for (int domain = 0; domain < O_COUNT; ++domain) {''', '''        const OwnedTape *owner = p;
        const OwnedMap *installed = NULL;
        int32_t pi = captured_event(p, ordered, categories[i]);
        if (pi < 0 && complete_accepted_owners && getenv("GOOSE_NATIVE_TRIPLE_CAPTURE_SPANS")) {
            owner = &complete_accepted_owners->side[WORKER];
            installed = complete_map;
            pi = installed_capture_event(owner, &installed[O_NODES], ordered, categories[i]);
        }
        if (wi < 0 || pi < 0) continue;
        if (installed)
            fprintf(stderr, "LIVE_COMPOSED_CAPTURE %" PRId64 " %" PRId64 " %" PRId64 " %d\\n",
                    worker, ordered, owner->events[pi].function, categories[i]);
        for (int domain = 0; domain < O_COUNT; ++domain) {
            if (installed && !installed[domain].alias) continue;''')
replace('''            OwnerSpan a = owner_span(w, wi, domain), b = owner_span(p, pi, domain);
            int64_t length = span_length(a, m->first, m->wlen);
            if (length <= 0 || length != span_length(b, m->first, m->plen)) continue;''', '''            OwnerSpan a = owner_span(w, wi, domain), b = owner_span(owner, pi, domain);
            int64_t prior_len = installed ? installed[domain].wlen : m->plen;
            int64_t length = span_length(a, m->first, m->wlen);
            if (length <= 0 || length != span_length(b, m->first, prior_len)) continue;''')
replace('''            if (assign_span(m, used, a, b, length, false)) {
                SPARSE_REQUIRE(assign_span(m, used, a, b, length, true));
                fprintf(stderr, "LIVE_PREP_CAPTURE_SPAN''', '''            bool paired = installed ?
                assign_composed_span(m, used, a, b, &installed[domain], length, false) :
                assign_span(m, used, a, b, length, false);
            if (paired) {
                if (installed)
                    SPARSE_REQUIRE(assign_composed_span(m, used, a, b, &installed[domain], length, true));
                else
                    SPARSE_REQUIRE(assign_span(m, used, a, b, length, true));
                fprintf(stderr, "LIVE_PREP_CAPTURE_SPAN''')
args.output.write_text(source)
