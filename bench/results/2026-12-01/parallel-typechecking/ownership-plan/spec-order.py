#!/usr/bin/env python3
"""Check planned specialization order against the ordinary semantic keys."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


point = "static void compare_allocation_plan(GRef p, GRef c) {"
assert source.count(point) == 1
source = source.replace(point, """static void compare_specialization_order(GRef p, GRef c) {
    const BuildAllocationMap *plan = &planned_ids[O_SPECS];
    const OwnerView ordered = {
        owner_table(p, c, T_P_nodes), owner_table(p, c, T_P_types), owner_table(p, c, T_P_symbols),
        owner_table(p, c, T_C_specializations), owner_table(p, c, T_C_bindings),
        owner_table(p, c, T_C_operation_functions), owner_table(p, c, T_P_node_extra_direct),
        owner_table(p, c, T_P_node_extras),
    };
    BodyKey *keys = malloc(MAX_BODY_KEYS * sizeof *keys);
    const OwnerKey **by_index = calloc((size_t)ordered.specializations.len + 1, sizeof *by_index);
    SPARSE_REQUIRE(keys && by_index);
    size_t count = owner_keys(&ordered, build_journal->common, keys);
    for (size_t i = 0; i < count; ++i) {
        const int64_t slot = keys[i].specialization;
        if (slot >= 0 && slot < ordered.specializations.len)
            by_index[slot] = &keys[i].key;
    }
    size_t equal = 0, differing = 0, missing = 0, duplicates = 0;
    const OwnedTape *branch = &build_journal->branch;
    for (size_t i = 0; i < branch->key_count; ++i) {
        const BodyKey *w = &branch->keys[i];
        if (w->specialization < plan->cut || w->specialization >= plan->end) continue;
        const int64_t canonical = plan->forward[w->specialization - plan->cut];
        if (canonical < 0 || canonical >= ordered.specializations.len) {
            differing++;
            continue;
        }
        const OwnerKey *key = by_index[canonical];
        if (!key) { missing++; continue; }
        if (key->count == w->key.count &&
            !memcmp(key->word, w->key.word, key->count * sizeof *key->word)) {
            equal++;
            duplicates += canonical < plan->prior;
        } else {
            if (differing < 6)
                fprintf(stderr, "LIVE_BUILD_ALLOC_SPEC_DIFFERENT %" PRId64 " %" PRId64
                        " %" PRId64 " %" PRId64 "\\n", w->specialization, canonical,
                        w->key.word[1], key->word[1]);
            differing++;
        }
    }
    fprintf(stderr, "LIVE_BUILD_ALLOC_SPEC %zu %zu %zu %zu %" PRId64 "\\n",
            equal, differing, missing, duplicates, plan->end - plan->cut);
    free(by_index);
    free(keys);
}

""" + point)
start = """static void compare_allocation_plan(GRef p, GRef c) {
    if (!allocation_plan_ready) return;"""
assert source.count(start) == 1
source = source.replace(start, start + "\n    compare_specialization_order(p, c);")
args.output.write_text(source)
