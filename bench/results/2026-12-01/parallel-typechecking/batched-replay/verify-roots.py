#!/usr/bin/env python3
"""Preserve unchanged scope fields and validate external root chains."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(a, b):
    global source
    if source.count(a) != 1:
        raise ValueError(f'expected one match for {a}')
    source = source.replace(a, b)


replace('''        /* Stable name and type-name rows carry a parser namespace token in
           scope. This field is outside the patch when the kind and value are
           unchanged. Keep the receiver's guarded entry value. */
        const bool keep_namespace = result.kind == patch->before.kind &&
                                    (result.kind == NK_NAME || result.kind == NK_TYPE_NAME) &&
                                    result.scope == patch->before.scope;''',
        '''        /* Preserve the guarded receiver field if the donor never
           changed it. Some existing syntax rows keep a namespace token
           in this slot even after type checking. */
        const bool keep_namespace = result.kind == patch->before.kind &&
                                    result.scope == patch->before.scope;''')
replace('''        if (keep_namespace) result.scope = patch->before.scope;''',
        '''        if (keep_namespace) result.scope = cell32(actual, offsetof(LiveNode, scope));''')
replace('''    int32_t root_type, root_symbol, root_scope;
    bool valid;''',
        '''    int32_t root_type, root_symbol, root_scope;
    uint64_t root_fingerprints[128];
    bool valid;''')
replace('static bool replay_sender_entry(GRef p, GRef c, const int64_t *at) {',
        r'''static uint64_t batch_root_fingerprint(GRef p, GRef c, int64_t index) {
    OwnerRows roots = owner_table(p, c, T_C_roots);
    OwnerRows symbols = owner_table(p, c, T_P_symbols);
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    uint64_t hash = UINT64_C(0x44720bef97b78b1c);
    size_t count = 0;
    while (index >= 0) {
        if (index >= roots.len || ++count > 128) return 0;
        const uint8_t *root = owner_row(roots, index, 16);
        int64_t symbol = cell32(root, 4);
        uint64_t key = (uint32_t)cell32(root, 8);
        if (symbol >= 0) {
            if (symbol >= symbols.len) return 0;
            const uint8_t *s = owner_row(symbols, symbol, 112);
            key = (key ^ (uint64_t)cell64(s, 0)) * UINT64_C(1099511628211);
            key = (key ^ (uint64_t)cell64(s, 40)) * UINT64_C(1099511628211);
            int64_t decl = cell64(s, 16);
            if (decl >= 0 && decl < nodes.len)
                key = (key ^ (uint32_t)cell32(owner_row(nodes, decl, 64), 20)) * UINT64_C(1099511628211);
        } else key ^= (uint64_t)symbol;
        hash = (hash ^ key) * UINT64_C(1099511628211);
        index = cell32(root, 12);
    }
    return hash;
}

static bool replay_sender_entry(GRef p, GRef c, const int64_t *at) {''')
replace('''    pack->root_scope = cell32(row, 56);
    return true;''',
        '''    pack->root_scope = cell32(row, 56);
    if (batch_active->id_count > sizeof pack->root_fingerprints / sizeof pack->root_fingerprints[0])
        return false;
    for (size_t i = 0; i < batch_active->id_count; i++)
        if (batch_active->ids[i].domain == O_ROOTS) {
            uint64_t fingerprint = batch_root_fingerprint(p, c, batch_active->ids[i].source);
            if (!fingerprint) return false;
            pack->root_fingerprints[i] = fingerprint;
        }
    return true;''')
replace('''    int64_t common[O_COUNT];
    for (size_t d = 0; d < O_COUNT; d++)
        common[d] = sender->base[d] < owned->base[d] ? sender->base[d] : owned->base[d];
    const DeltaChecker *checker''',
        r'''    for (size_t i = 0; i < batch_active->id_count; i++)
        if (batch_active->ids[i].domain == O_ROOTS &&
            replay_packet->root_fingerprints[i] != batch_root_fingerprint(p, c, batch_active->ids[i].receiver)) {
            fprintf(stderr, "LIVE_BATCH_ROOT_GUARD %" PRId64 " %" PRId64 "\n",
                    batch_active->ids[i].source, batch_active->ids[i].receiver);
            return false;
        }
    int64_t common[O_COUNT];
    for (size_t d = 0; d < O_COUNT; d++)
        common[d] = sender->base[d] < owned->base[d] ? sender->base[d] : owned->base[d];
    const DeltaChecker *checker''')
args.output.write_text(source)
