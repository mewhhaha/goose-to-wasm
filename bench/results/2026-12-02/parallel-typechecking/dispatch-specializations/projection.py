#!/usr/bin/env python3
"""Check the already identified std::sort allocation tree at the dispatch cut."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("tree", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


previous = args.tree.read_text()
begin = previous.index('static bool same_owner_structure(')
end = previous.index("''' + anchor)", begin)
functions = previous[begin:end]
functions = functions.replace('compose_sort_allocations(GRef p, GRef c, int64_t worker, int64_t prior)',
                              'compose_sort_allocations(int64_t worker, int64_t prior)')
functions = functions.replace('    (void)p;\n    (void)c;\n', '')
replace(
    "static void live_capture_aliases(GRef p, GRef c);\nstatic bool map_complete[O_COUNT];",
    "static void live_capture_aliases(GRef p, GRef c);\n"
    "static void try_dispatch_sort_projection(GRef p, GRef c);\n"
    "static bool map_complete[O_COUNT];",
)
replace(
    """    free(types_used);
    free(symbols_used);
    const int needed[] = {O_NODES, O_TOKENS, O_TYPES, O_SYMBOLS, O_SCOPES};""",
    """    free(types_used);
    free(symbols_used);
    if (three_checkpoints && stream_stage == 1 && stream_target == 1028544 &&
        getenv("GOOSE_DISPATCH_SORT_PROJECTION"))
        try_dispatch_sort_projection(p, c);
    const int needed[] = {O_NODES, O_TOKENS, O_TYPES, O_SYMBOLS, O_SCOPES};""",
)
anchor = 'static bool frontier_alias(void);\nstatic void trace_prepare_specializations'
replace(anchor, functions + r'''
static void try_dispatch_sort_projection(GRef p, GRef c) {
    const OwnedMap *spec = &native_maps[O_SPECS];
    const int64_t local_id = 1819, prior_id = 1779;
    if (local_id < spec->first || local_id >= spec->wlen || prior_id >= spec->plen)
        return;

    const LiveAppends work = live_appends(T_C_specializations);
    const OwnerRows prior = owner_table(p, c, T_C_specializations);
    const uint8_t *local = live_append(work, local_id);
    const uint8_t *ordered = owner_row(prior, prior_id, 56);
    const LiveAppends local_symbols = live_appends(T_P_symbols);
    const OwnerRows ordered_symbols = owner_table(p, c, T_P_symbols);
    const int64_t ls = cell64(local, 8), ps = cell64(ordered, 8);
    if (ls < local_symbols.first || ls >= local_symbols.len || ps < 0 ||
        ps >= ordered_symbols.len) return;
    const int64_t worker = cell64(live_append(local_symbols, ls), 16);
    const int64_t coordinator = cell64(owner_row(ordered_symbols, ps, 112), 16);
    const int64_t existing = spec->alias[local_id - spec->first];
    const int64_t template_id = cell64(local, 0), prior_template = cell64(ordered, 0);
    fprintf(stderr, "LIVE_DISPATCH_SORT_PAIR %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            local_id, prior_id, existing, worker, coordinator, template_id, prior_template);
    if (template_id != 4210 || prior_template != 4210 || existing != prior_id ||
        !known_id_equal(O_NODES, worker, coordinator) ||
        !known_id_equal(O_SYMBOLS, ls, ps) ||
        cell64(local, 24) != cell64(ordered, 24)) return;
    const LiveAppends bindings = live_appends(T_C_bindings);
    const OwnerRows prior_bindings = owner_table(p, c, T_C_bindings);
    for (int64_t j = 0; j < cell64(local, 24); ++j) {
        const uint8_t *a = live_append(bindings, cell64(local, 16) + j);
        const uint8_t *b = owner_row(prior_bindings, cell64(ordered, 16) + j, 25);
        if (!known_id_equal(O_NODES, cell64(a, 0), cell64(b, 0)) ||
            !known_id_equal(O_TYPES, cell64(a, 8), cell64(b, 8)) ||
            a[24] != b[24]) return;
    }
    compose_sort_allocations(worker, coordinator);
}

''' + anchor)
args.output.write_text(source)
