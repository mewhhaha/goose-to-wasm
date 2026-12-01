"""Generate a selective reader for the inherited-node rewrite packet."""
import sys
from pathlib import Path

source, output = map(Path, sys.argv[1:])
code = source.read_text()

reader = r'''
static size_t rewrite_field_offset(unsigned bits, unsigned field) {
    unsigned before = bits & ((1U << field) - 1);
    return 8U * (__builtin_popcount(before) + __builtin_popcount(before & 3U));
}

static const uint8_t *scan_rewrite_fields(const uint8_t **cursor, const uint8_t *end,
                                          unsigned *fields, uint32_t *node) {
    const uint8_t *data = *cursor;
    uint16_t mask;
    SPARSE_REQUIRE(end - data >= 6);
    memcpy(node, data, 4);
    memcpy(&mask, data + 4, 2);
    *fields = mask & ((1U << LF_COUNT) - 1);
    size_t size = 6 + rewrite_field_offset(*fields, LF_COUNT) + ((*fields >> LF_AUX) & 1);
    SPARSE_REQUIRE((size_t)(end - data) >= size);
    *cursor += size;
    return data + 6;
}

static void live_rewrite_aliases_selective(GRef p, GRef c, bool call_aux) {
    const SparseDiff *delta = &native_shared->tables[T_P_nodes];
    const uint8_t *base = native_shared->data + delta->mutations;
    const uint8_t *end = native_shared->data + delta->appended;
    OwnedMap *node_map = &native_maps[O_NODES], *scope_map = &native_maps[O_SCOPES];
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    enum { LINKS = ((1U << (LF_THIRD + 1)) - 1) & ~((1U << LF_FIRST) - 1) };
    const unsigned eligible = LINKS | (call_aux ? 1U << LF_AUX : 0);
    size_t paired = 0, lexical = 0, auxiliary = 0;

    // Most packet rows only update flags, types, or symbols. Decode
    // potential links first, and read the coordinator row only if an
    // unresolved post-launch node could need an alias.
    bool *nodes_used = live_prior_usage(node_map), *scopes_used = live_prior_usage(scope_map);
    RewriteMatcher match = {
        .nodes = {node_map, nodes_used, nodes, live_appends(T_P_nodes)},
        .scopes = {scope_map, scopes_used, owner_table(p, c, T_C_scopes), live_appends(T_C_scopes)},
        .tags = native_shared->data + native_shared->node_tags,
    };
    for (int pass = 0; pass < 2; ++pass) {
        size_t initial = paired;
        const uint8_t *cursor = base;
        for (int64_t i = 0; i < delta->count; ++i) {
            unsigned bits;
            uint32_t node;
            const uint8_t *data = scan_rewrite_fields(&cursor, end, &bits, &node);
            unsigned links = bits & eligible;
            if (!links) continue;
            const uint8_t *anchor = NULL;
            int32_t prior_kind = 0;
            while (links) {
                unsigned field = (unsigned)__builtin_ctz(links);
                links &= links - 1;
                const uint8_t *pair = data + rewrite_field_offset(bits, field);
                int32_t local = cell32(pair, 4);
                if (local < node_map->first || local >= node_map->wlen ||
                    node_map->alias[local - node_map->first] >= 0)
                    continue;
                if (!anchor) {
                    anchor = owner_row(nodes, node, 64);
                    prior_kind = cell32(anchor, 16);
                    int32_t prior_token = cell32(anchor, 20);
                    int32_t token = (bits & (1U << LF_TOKEN)) ?
                        cell32(data + rewrite_field_offset(bits, LF_TOKEN), 4) : prior_token;
                    if (((bits & (1U << LF_KIND)) &&
                         cell32(data + rewrite_field_offset(bits, LF_KIND), 4) != prior_kind) ||
                        !known_id_equal(O_TOKENS, token, prior_token))
                        break;
                }
                bool is_aux = field == LF_AUX;
                if (is_aux && (prior_kind != 20 || pair[8])) continue;
                int32_t canonical = cell32(anchor, is_aux ? 60 : 24 + 4 * (field - LF_FIRST));
                if (canonical < node_map->first || canonical >= node_map->plen ||
                    nodes_used[canonical - node_map->first] || canonical == cell32(pair, 0))
                    continue;
                match.size = 0;
                if (!match_rewrite(&match, local, canonical, 0)) {
                    undo_rewrites(&match);
                    continue;
                }
                if (is_aux) ++auxiliary;
                for (size_t step = 0; step < match.size; ++step) {
                    if (match.steps[step].table == &match.nodes) ++paired;
                    else ++lexical;
                }
            }
        }
        SPARSE_REQUIRE(cursor == end);
        if (paired == initial) break;
    }
    free(nodes_used);
    free(scopes_used);
    fprintf(stderr, "LIVE_REWRITE_ALIASES %zu %zu\n", paired, lexical);
    if (call_aux) fprintf(stderr, "LIVE_CALL_AUX_ALIASES %zu\n", auxiliary);
}
'''
old = '''static void live_rewrite_aliases(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_REWRITE_ALIASES")) return;'''
new = reader + old + '''
    if (getenv("GOOSE_NATIVE_SELECTIVE_REWRITE")) {
        live_rewrite_aliases_selective(p, c, getenv("GOOSE_NATIVE_CALL_AUX_ALIASES") != NULL);
        return;
    }'''
assert code.count(old) == 1
output.write_text(code.replace(old, new))
