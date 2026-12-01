#!/usr/bin/env python3
"""Use already paired nodes to propose earlier type, symbol and scope allocations."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


point = "static bool refine_allocation_nodes(GRef p, GRef c) {"
assert source.count(point) == 1
source = source.replace(point, """static void refine_referenced_allocations(const BuildAllocationMap *nodes,
                                          const uint8_t *saved, OwnerRows ordered) {
    int64_t *inverse[O_COUNT] = {0};
    size_t accepted[O_COUNT] = {0};
    const int domains[] = {O_TYPES, O_SYMBOLS, O_SCOPES};
    for (size_t i = 0; i < DELTA_COUNT(domains); ++i) {
        const int domain = domains[i];
        const BuildAllocationMap *map = &planned_ids[domain];
        inverse[domain] = malloc(((size_t)map->prior + 1) * sizeof **inverse);
        SPARSE_REQUIRE(inverse[domain]);
        memset(inverse[domain], 0xff, (size_t)map->prior * sizeof **inverse);
        for (int64_t j = 0; j < map->end - map->cut; ++j)
            if (map->forward[j] >= 0) inverse[domain][map->forward[j]] = j;
    }
    for (int pass = 0; pass < 2; ++pass) {
        for (int64_t n = 0; n < nodes->end - nodes->cut; ++n) {
            const int64_t canonical = nodes->forward[n];
            if (canonical < 0 || canonical >= ordered.len) continue;
            const uint8_t *worker = saved + n * sizeof(LiveNode);
            const uint8_t *prior = owner_row(ordered, canonical, sizeof(LiveNode));
            const uint8_t tags = build_tail_tags[n];
            struct { int domain; int64_t from, into; } pairs[LF_COUNT];
            size_t count = 0;
            bool valid = true;
            for (size_t field = 0; field < LF_COUNT; ++field) {
                const int domain = build_reference_domain(field, tags);
                const int64_t a = build_field(worker, field), b = build_field(prior, field);
                if (domain < 0 || a < 0) {
                    if (a != b) valid = false;
                    continue;
                }
                if (a < build_meta->cut[own_table[domain]]) {
                    if (build_prefix_id(domain, a) != b) valid = false;
                    continue;
                }
                const BuildAllocationMap *map = &planned_ids[domain];
                if (!map->forward || a >= map->end || b < 0 || b >= map->prior) {
                    valid = false;
                    continue;
                }
                const int64_t index = a - map->cut, known = map->forward[index];
                if (known >= 0) {
                    if (known != b) valid = false;
                    continue;
                }
                if (!inverse[domain] || map->blocked[index] || inverse[domain][b] >= 0) {
                    valid = false;
                    continue;
                }
                for (size_t i = 0; i < count; ++i)
                    if (pairs[i].domain == domain &&
                        (pairs[i].from == index) != (pairs[i].into == b))
                        valid = false;
                pairs[count].domain = domain;
                pairs[count].from = index;
                pairs[count++].into = b;
            }
            if (!valid) continue;
            for (size_t i = 0; i < count; ++i) {
                const int domain = pairs[i].domain;
                if (planned_ids[domain].forward[pairs[i].from] >= 0) continue;
                planned_ids[domain].forward[pairs[i].from] = pairs[i].into;
                inverse[domain][pairs[i].into] = pairs[i].from;
                accepted[domain]++;
            }
        }
    }
    for (size_t i = 0; i < DELTA_COUNT(domains); ++i) {
        int d = domains[i];
        fprintf(stderr, "LIVE_BUILD_ALLOC_REFERENCES %d %zu\\n", d, accepted[d]);
        free(inverse[d]);
    }
}

""" + point)
mark = '    fprintf(stderr, "LIVE_BUILD_ALLOC_REUSE %zu %zu %zu %zu\\n",'
assert source.count(mark) == 1
source = source.replace(mark, """    if (getenv("GOOSE_NATIVE_ALLOC_REUSE_REFERENCES"))
        refine_referenced_allocations(map, saved, ordered);
""" + mark)
args.output.write_text(source)
