#!/usr/bin/env python3
"""Try the existing structural node matcher on paired closure captures."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace(
    "static bool map_complete[O_COUNT];",
    """static void live_capture_aliases(GRef p, GRef c);
static bool map_complete[O_COUNT];""",
)
replace(
    """    if (getenv("GOOSE_NATIVE_FUNCTION_DECLARATION_ALIASES"))
        live_declaration_aliases(p, c, true);
    free(types_used);""",
    """    if (getenv("GOOSE_NATIVE_FUNCTION_DECLARATION_ALIASES"))
        live_declaration_aliases(p, c, true);
    if (ordered_prelude_mode && getenv("GOOSE_NATIVE_DIRECT_EXTRA_ALIASES"))
        live_capture_aliases(p, c);
    free(types_used);""",
)
replace(
    "static void checkpoint_alias_extras(void) {",
    """static void live_capture_aliases(GRef p, GRef c) {
    OwnedMap *nodes = &native_maps[O_NODES], *scopes = &native_maps[O_SCOPES];
    bool *nodes_used = live_prior_usage(nodes), *scopes_used = live_prior_usage(scopes);
    RewriteMatcher match = {
        .nodes = {nodes, nodes_used, owner_table(p, c, T_P_nodes), live_appends(T_P_nodes)},
        .scopes = {scopes, scopes_used, owner_table(p, c, T_C_scopes), live_appends(T_C_scopes)},
        .tags = native_shared->data + native_shared->node_tags,
    };
    OwnerRows prior = state.before[T_P_node_extras];
    OwnerRows direct = state.before[T_P_node_extra_direct], hashed = state.before[T_P_node_extra_slots];
    LiveAppends extras = live_appends(T_P_node_extras);
    size_t accepted = 0, rejected = 0;
    for (int64_t i = extras.first; i < extras.len; ++i) {
        const uint8_t *raw = live_append(extras, i);
        int32_t raw_key = cell32(raw, 0);
        if (raw_key < 0 || cell32(raw, 8) < 0) continue;
        int64_t key = live_node_id(O_NODES, raw_key);
        if (key < 0) continue;
        int32_t entry = checkpoint_extra(prior, direct, hashed, key);
        if (entry < 0) continue;
        const uint8_t *ordered = owner_row(prior, entry, 32);
        if (cell32(ordered, 8) < 0 || known_id_equal(O_NODES, cell32(raw, 8), cell32(ordered, 8))) continue;

        uint8_t relocated[32];
        memcpy(relocated, raw, sizeof relocated);
        state_relocate(T_P_node_extras, relocated);
        if (memcmp(relocated, ordered, 8) || memcmp(relocated + 12, ordered + 12, 20)) continue;

        int32_t a = cell32(raw, 8), b = cell32(ordered, 8);
        if (match_rewrite(&match, a, b, 0)) {
            ++accepted;
            match.size = 0;
        } else {
            ++rejected;
            undo_rewrites(&match);
            fprintf(stderr, "LIVE_CAPTURE_ALIAS_REJECT %" PRId64 " %d %d\\n", key, a, b);
        }
    }
    fprintf(stderr, "LIVE_CAPTURE_ALIAS %zu %zu\\n", accepted, rejected);
    free(scopes_used);
    free(nodes_used);
}

static void checkpoint_alias_extras(void) {""",
)
args.output.write_text(source)
