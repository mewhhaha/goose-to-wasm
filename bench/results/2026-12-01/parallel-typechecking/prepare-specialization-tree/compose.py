#!/usr/bin/env python3
"""Try resolving speculative specialization instances against the ordered prefix."""
import sys
from pathlib import Path


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    return text.replace(old, new)


source, output = map(Path, sys.argv[1:])
text = source.read_text()
text = replace(text, """    if (cell64(a, 0) != cell64(b, 0) || cell64(a, 24) != cell64(b, 24) ||
        !instance_can_alias(sm, symbols, symbol_w, symbol_p)) return false;""",
               """    if (!known_id_equal(O_NODES, cell64(a, 0), cell64(b, 0)) ||
        cell64(a, 24) != cell64(b, 24) ||
        !instance_can_alias(sm, symbols, symbol_w, symbol_p)) return false;""")
text = replace(text, """static void live_capture_aliases(GRef p, GRef c);
static bool map_complete[O_COUNT];""",
               """static void live_capture_aliases(GRef p, GRef c);
static void compose_prepare_instances(GRef p, GRef c);
static bool map_complete[O_COUNT];""")
text = replace(text, """    free(types_used);
    free(symbols_used);
    const int needed[] = {O_NODES, O_TOKENS, O_TYPES, O_SYMBOLS, O_SCOPES};""",
               """    free(types_used);
    free(symbols_used);
    if (three_checkpoints && stream_target == 1028544 &&
        getenv("GOOSE_COMPOSE_PREPARE_INSTANCES"))
        compose_prepare_instances(p, c);
    const int needed[] = {O_NODES, O_TOKENS, O_TYPES, O_SYMBOLS, O_SCOPES};""")
text = replace(text, """static void captured_owner_spans(int64_t worker, int64_t ordered,
                                 bool *node_usage, bool *scope_usage) {""",
               """static void compose_owner_spans(int64_t worker, int64_t ordered,
                                bool *node_usage, bool *scope_usage, bool instance) {""")
text = replace(text, """    const int categories[] = {11, 1};
    for (size_t i = 0; i < sizeof categories / sizeof *categories; ++i) {""",
               """    const int categories[] = {11, 1, 3};
    size_t count = instance ? 3 : 2;
    for (size_t i = 0; i < count; ++i) {""")
text = replace(text, """        if (wi < 0 || pi < 0) continue;
        if (installed)
            fprintf(stderr, "LIVE_COMPOSED_CAPTURE""",
               """        if (pi < 0 && instance && first_accepted_owners) {
            owner = &first_accepted_owners->side[WORKER];
            installed = stream_map;
            pi = installed_capture_event(owner, &installed[O_NODES], ordered, categories[i]);
        }
        if (instance)
            fprintf(stderr, "LIVE_SPEC_OWNER %" PRId64 " %" PRId64 " %d %d %d %d\\n",
                    worker, ordered, categories[i], wi, pi,
                    installed == stream_map ? 1 : installed == complete_map ? 2 : 0);
        if (wi < 0 || pi < 0) continue;
        if (installed)
            fprintf(stderr, "LIVE_COMPOSED_CAPTURE""")
text = replace(text, """                captured_owner_spans(raw_key, key, nodes_used, scopes_used);""",
               """                compose_owner_spans(raw_key, key, nodes_used, scopes_used, false);""")
text = replace(text, """static void checkpoint_alias_extras(void) {""", r"""
static bool same_prepare_bindings(LiveAppends work, OwnerRows prior,
                                  const uint8_t *a, const uint8_t *b) {
    if (!known_id_equal(O_NODES, cell64(a, 0), cell64(b, 0)) ||
        cell64(a, 24) != cell64(b, 24)) return false;
    for (int64_t i = 0; i < cell64(a, 24); i++) {
        const uint8_t *wb = live_append(work, cell64(a, 16) + i);
        const uint8_t *pb = owner_row(prior, cell64(b, 16) + i, 25);
        if (!known_id_equal(O_NODES, cell64(wb, 0), cell64(pb, 0)) ||
            !known_id_equal(O_TYPES, cell64(wb, 8), cell64(pb, 8)) ||
            wb[24] != pb[24]) return false;
    }
    return true;
}

static void compose_prepare_instances(GRef p, GRef c) {
    // Tentative span pairing is available only in the ordered diagnostic.
    // It must pass the full IR and result checks before acceptance is enabled.
    SPARSE_REQUIRE(getenv("GOOSE_NATIVE_THREE_AUDIT_PREPARE") ||
                   getenv("GOOSE_COMPOSE_PREPARE_INSTALL"));
    OwnedMap *nm = &native_maps[O_NODES], *sm = &native_maps[O_SYMBOLS];
    OwnedMap *im = &native_maps[O_SPECS], *sc = &native_maps[O_SCOPES];
    bool *nodes = live_prior_usage(nm), *symbols = live_prior_usage(sm);
    bool *specs = live_prior_usage(im), *scopes = live_prior_usage(sc);
    LiveAppends work = live_appends(T_C_specializations);
    LiveAppends work_bindings = live_appends(T_C_bindings);
    LiveAppends work_symbols = live_appends(T_P_symbols);
    OwnerRows prior = owner_table(p, c, T_C_specializations);
    OwnerRows prior_bindings = owner_table(p, c, T_C_bindings);
    OwnerRows prior_symbols = owner_table(p, c, T_P_symbols);
    unsigned matched = 0, paired = 0;
    for (int64_t i = im->first; i < im->wlen; i++) {
        if (im->alias[i - im->first] >= 0) continue;
        const uint8_t *a = live_append(work, i);
        int64_t original = cell64(a, 0);
        if (!live_predecessor_id(nm, &original)) continue;
        int64_t found = -1;
        for (int64_t j = im->first; j < prior.len; j++) {
            const uint8_t *candidate = owner_row(prior, j, 56);
            if (cell64(candidate, 0) != original ||
                !same_prepare_bindings(work_bindings, prior_bindings, a, candidate)) continue;
            if (found >= 0) { found = -1; break; }
            found = j;
        }
        if (found < 0) continue;
        matched++;
        const uint8_t *b = owner_row(prior, found, 56);
        int64_t ws = cell64(a, 8), ps = cell64(b, 8);
        if (ws < work_symbols.first || ws >= work_symbols.len ||
            ps < sm->first || ps >= prior_symbols.len) continue;
        BodyKey w = {.function = cell64(live_append(work_symbols, ws), 16), .specialization = i};
        BodyKey old = {.function = cell64(owner_row(prior_symbols, ps, 112), 16), .specialization = found};
        if (!pair_instance(&w, &old, p, c, nodes, symbols, specs)) {
            fprintf(stderr, "LIVE_PREP_SPEC_BLOCKED %" PRId64 " %" PRId64
                            " %" PRId64 " %" PRId64 "\n",
                    i, found, w.function, old.function);
            continue;
        }
        paired++;
        fprintf(stderr, "LIVE_PREP_SPEC_PAIRED %" PRId64 " %" PRId64
                        " %" PRId64 " %" PRId64 "\n",
                i, found, w.function, old.function);
        compose_owner_spans(w.function, old.function, nodes, scopes, true);
        // Recreate usage after applying exclusive owner spans, which can add
        // new bindings and resolve the symbols used by later child instances.
        free(symbols);
        free(specs);
        symbols = live_prior_usage(sm);
        specs = live_prior_usage(im);
    }
    fprintf(stderr, "LIVE_PREP_SPEC_COMPOSE %u %u\n", matched, paired);
    free(scopes);
    free(specs);
    free(symbols);
    free(nodes);
}

static void checkpoint_alias_extras(void) {""")
output.write_text(text)
