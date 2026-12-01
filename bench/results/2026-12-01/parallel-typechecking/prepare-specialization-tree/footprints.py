#!/usr/bin/env python3
"""Compare the full allocation footprints of the two largest ready bodies."""
import sys
from pathlib import Path


source, output = map(Path, sys.argv[1:])
text = source.read_text()
anchor = "static void compose_sort_allocations(GRef p, GRef c, int64_t worker, int64_t prior) {"
assert text.count(anchor) == 1
text = text.replace(anchor, r'''static void inspect_prepare_reuse_footprints(void) {
    const int64_t targets[][3] = {{549756, 2057, 743}, {524690, 1480, 109},
                                   {539876, 1383, 9}};
    const OwnedTape *w = &owned->side[WORKER], *p = &owned->side[PREDECESSOR];
    for (size_t i = 0; i < sizeof targets / sizeof *targets; i++) {
        int64_t fn = targets[i][0];
        int32_t wi = targets[i][1], pi = targets[i][2];
        if (wi >= w->count || pi >= p->count) continue;
        const OwnedEvent *a = &w->events[wi], *b = &p->events[pi];
        if (a->function != fn || b->function != fn || a->category != 1 || b->category != 1)
            continue;
        fprintf(stderr, "LIVE_PREP_REUSE_TREE %" PRId64 " %d %d %d\n",
                fn, wi, pi, same_owner_structure(w, wi, p, pi, a, b));
        for (int domain = 0; domain < O_COUNT; domain++) {
            bool equal = same_allocation_shape(w, wi, p, pi, a->begin[domain],
                                               b->begin[domain], domain);
            fprintf(stderr, "LIVE_PREP_REUSE_DOMAIN %" PRId64 " %d %" PRId64
                            " %" PRId64 " %d\n", fn, domain,
                    a->end[domain] - a->begin[domain], b->end[domain] - b->begin[domain], equal);
        }
    }
}

''' + anchor)
anchor = """    if (getenv("GOOSE_COMPOSE_SORT_TREE")) {"""
assert text.count(anchor) == 1
text = text.replace(anchor, """    if (getenv("GOOSE_PREPARE_REUSE_FOOTPRINTS"))
        inspect_prepare_reuse_footprints();
""" + anchor)
output.write_text(text)
