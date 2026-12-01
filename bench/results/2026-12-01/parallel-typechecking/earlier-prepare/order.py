#!/usr/bin/env python3
"""Check the frozen Blot2 prepare packet's specialization count before installing."""
import sys
from pathlib import Path


source, output = map(Path, sys.argv[1:])
text = source.read_text()
anchor = "static bool live_project_nodes(GRef p, GRef c) {"
assert text.count(anchor) == 1
text = text.replace(anchor, r'''static void trace_prepare_specializations(const OwnedMap *map) {
    LiveAppends work = live_appends(T_C_specializations);
    LiveAppends bindings = live_appends(T_C_bindings);
    OwnerRows prior = state.before[T_C_specializations];
    OwnerRows prior_bindings = state.before[T_C_bindings];
    for (int64_t slot = map->first; slot < map->wlen; slot++) {
        if (map->alias[slot - map->first] >= 0) continue;
        const uint8_t *spec = live_append(work, slot);
        int64_t original = live_node_id(O_NODES, cell64(spec, 0));
        int64_t count = cell64(spec, 24);
        int64_t same_template = 0, same_bindings = 0;
        for (int64_t id = 0; id < prior.len; id++) {
            const uint8_t *old = owner_row(prior, id, 56);
            if (cell64(old, 0) != original || cell64(old, 24) != count) continue;
            same_template++;
            int64_t matched = 0;
            for (int64_t i = 0; i < count; i++) {
                const uint8_t *a = live_append(bindings, cell64(spec, 16) + i);
                const uint8_t *b = owner_row(prior_bindings, cell64(old, 16) + i, 25);
                if (live_node_id(O_NODES, cell64(a, 0)) != cell64(b, 0) ||
                    live_node_id(O_TYPES, cell64(a, 8)) != cell64(b, 8) ||
                    a[24] != b[24]) break;
                matched++;
            }
            if (matched == count) same_bindings++;
        }
        fprintf(stderr, "LIVE_PREP_SPEC_KEY %" PRId64 " %" PRId64 " %" PRId64
                        " %" PRId64 " %" PRId64 "\n",
                slot, original, count, same_template, same_bindings);
    }
}

static bool prepare_specialization_count_matches(void) {
    if (!three_checkpoints || stream_stage != 1 || stream_target != 1028544)
        return true;
    const OwnedMap *map = &native_maps[O_SPECS];
    int64_t projected = map->plen;
    for (int64_t i = map->first; i < map->wlen; i++)
        projected += map->alias[i - map->first] < 0;
    // The audited ordered return for this pinned Blot2 workload has 3327 rows.
    // The explicit three-way audit may still compare a rejected projection.
    if (getenv("GOOSE_PREPARE_SPEC_TRACE")) trace_prepare_specializations(map);
    fprintf(stderr, "LIVE_PREP_SPEC_COUNT %" PRId64 " %" PRId64 "\n", map->plen, projected);
    if (projected == 3327 || getenv("GOOSE_NATIVE_THREE_AUDIT_PREPARE"))
        return true;
    fputs("LIVE_PREP_SPEC_REJECT\n", stderr);
    return false;
}

''' + anchor)
anchor = """    if (!prepare_copy_available())
        return false;
    state_before_nodes();"""
assert text.count(anchor) == 1
text = text.replace(anchor, """    if (!prepare_copy_available() || !prepare_specialization_count_matches())
        return false;
    state_before_nodes();""")
output.write_text(text)
