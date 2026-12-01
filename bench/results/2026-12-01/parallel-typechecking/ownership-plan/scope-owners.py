#!/usr/bin/env python3
"""Pair private scopes of an already checked function in its allocation order."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

point = "static bool refine_allocation_nodes(GRef p, GRef c) {"
assert source.count(point) == 1
source = source.replace(point, """static bool build_read_worker_row(int table, int64_t id, unsigned char *out, size_t width);

typedef struct { int64_t owner, slot; } BuildScopeChoice;

static int build_scope_choice(const void *left, const void *right) {
    const BuildScopeChoice *a = left, *b = right;
    return a->owner == b->owner ? cmp_i64(a->slot, b->slot) : cmp_i64(a->owner, b->owner);
}

static int64_t planned_scope_target(const BuildAllocationMap *map, int64_t id,
                                    const int64_t *group, const BuildScopeChoice *target,
                                    size_t count) {
    if (id < 0) return id;
    if (id < map->cut) return build_prefix_id(O_SCOPES, id);
    if (id >= map->end) return -1;
    const int64_t known = map->forward[id - map->cut];
    if (known >= 0) return known;
    for (size_t i = 0; i < count; ++i)
        if (group[i] == id) return target[i].slot;
    return -1;
}

static void refine_private_scopes(GRef p, GRef c) {
    BuildAllocationMap *map = &planned_ids[O_SCOPES];
    const OwnerRows ordered = owner_table(p, c, T_C_scopes);
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const OwnedTape *branch = &build_journal->branch;
    uint8_t *used = calloc((size_t)map->prior + 1, 1);
    BuildScopeChoice *choices = malloc(((size_t)map->prior + 1) * sizeof *choices);
    SPARSE_REQUIRE(used && choices);
    for (int64_t id = 0; id < map->cut; ++id) {
        const int64_t dst = build_prefix_id(O_SCOPES, id);
        if (dst >= 0 && dst < map->prior) used[dst] = 1;
    }
    for (int64_t id = 0; id < map->end - map->cut; ++id) {
        const int64_t dst = map->forward[id];
        if (dst >= 0) used[dst] = 1;
    }
    size_t count = 0;
    for (int64_t id = 0; id < map->prior; ++id) {
        if (used[id]) continue;
        const int64_t owner = cell64(owner_row(ordered, id, 94), 8);
        if (owner >= 0) choices[count++] = (BuildScopeChoice){owner, id};
    }
    qsort(choices, count, sizeof *choices, build_scope_choice);
    size_t aliased = 0, batches = 0;
    for (int32_t e = 0; e < branch->count; ++e) {
        const OwnedEvent *event = &branch->events[e];
        if (event->category != 1 || event->function < 0 ||
            event->function >= build_meta->cut[T_P_nodes]) continue;
        const int64_t owner = build_prefix_id(O_NODES, event->function);
        if (owner < 0 || owner >= nodes.len || !(cell64(owner_row(nodes, owner, 64), 8) & 256))
            continue;
        size_t first = 0, high = count;
        while (first < high) {
            size_t mid = first + (high - first) / 2;
            if (choices[mid].owner < owner) first = mid + 1;
            else high = mid;
        }
        size_t after = first;
        while (after < count && choices[after].owner == owner) ++after;
        if (after == first || after - first > 256) continue;

        int64_t proposed[256];
        unsigned char raw[256][94];
        size_t members = 0;
        OwnerSpan ranges = owner_span(branch, e, O_SCOPES);
        int64_t lo, hi;
        bool valid = true;
        while (valid && owner_span_next(&ranges, &lo, &hi)) {
            if (lo < map->cut || hi > map->end) { valid = false; break; }
            for (int64_t id = lo; id < hi; ++id) {
                if (map->forward[id - map->cut] >= 0) continue;
                if (members == after - first || map->blocked[id - map->cut] ||
                    !build_read_worker_row(T_C_scopes, id, raw[members], 94)) {
                    valid = false;
                    break;
                }
                if (cell64(raw[members], 8) == event->function) proposed[members++] = id;
            }
        }
        if (!valid || members != after - first) continue;
        for (size_t i = 0; i < members; ++i) {
            const uint8_t *a = raw[i];
            const int64_t slot = choices[first + i].slot;
            const uint8_t *b = owner_row(ordered, slot, 94);
            const int64_t ns = cell64(a, 24);
            if (used[slot] || cell64(a, 16) != cell64(b, 16) ||
                (ns < 0 ? ns : build_prefix_id(O_NODES, ns)) != cell64(b, 24) ||
                planned_scope_target(map, cell64(a, 0), proposed, choices + first, members) != cell64(b, 0) ||
                planned_scope_target(map, cell64(a, 32), proposed, choices + first, members) != cell64(b, 32) ||
                memcmp(a + 56, b + 56, 6)) {
                valid = false;
                break;
            }
        }
        if (!valid) continue;
        batches++;
        aliased += members;
        for (size_t i = 0; i < members; ++i) {
            const int64_t slot = choices[first + i].slot;
            map->forward[proposed[i] - map->cut] = slot;
            used[slot] = 1;
        }
        fprintf(stderr, "LIVE_BUILD_ALLOC_SCOPE_OWNER %" PRId64 " %zu\\n", owner, members);
    }
    fprintf(stderr, "LIVE_BUILD_ALLOC_SCOPE_OWNERS %zu %zu\\n", batches, aliased);
    free(choices);
    free(used);
}

""" + point)
mark = '    if (getenv("GOOSE_NATIVE_ALLOC_REUSE_REFERENCES"))\n        refine_referenced_allocations(map, saved, ordered);'
assert source.count(mark) == 1
source = source.replace(mark, mark + """
    if (getenv("GOOSE_NATIVE_ALLOC_REUSE_SCOPES")) refine_private_scopes(p, c);""")
args.output.write_text(source)
