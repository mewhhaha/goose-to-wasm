#!/usr/bin/env python3
"""Keep the per-declaration specialization lists when their hash grows."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('    bool changed_names, changed_type_keys, changed_extra_keys;', '''    bool changed_names, changed_type_keys, changed_extra_keys;
    bool changed_spec_owner, changed_spec_hash;''')
replace('                    if (table == T_P_node_extras && at == 0) state.changed_extra_keys = true;',
        '''                    if (table == T_P_node_extras && at == 0) state.changed_extra_keys = true;
                    if (table == T_C_specializations) {
                        if (at == 0) state.changed_spec_owner = true;
                        if (at == 32) state.changed_spec_hash = true;
                    }''')
replace('''    bool extend = fast_state && cap == state.before[T_C_spec_hash_table].len;
    int64_t start = extend ? state.before[T_C_specializations].len : 0;
    for (int64_t i = start; i < specs.len; i++) {''',
        '''    const int64_t prefix = state.before[T_C_specializations].len;
    bool extend_hash = fast_state && !state.changed_spec_hash &&
                       cap == state.before[T_C_spec_hash_table].len;
    bool extend_owners = fast_state && !state.changed_spec_owner &&
                         (extend_hash || getenv("GOOSE_NATIVE_SPEC_OWNER_PREFIX"));
    const int64_t owner_start = extend_owners ? prefix : 0;
    const int64_t hash_start = extend_hash ? prefix : 0;
    for (int64_t i = owner_start; i < specs.len; i++) {''')
replace('''    int64_t first = extend ? state.before[T_C_specialization_rows].len : 0;
    if (!extend) memset(hash.data, 0xff, (size_t)cap * 4);
    else state.extended_indexes |= 4;
    memset(owners.data + (size_t)first * 16, 0xff, (size_t)(len - first) * 16);
    for (int64_t i = start; i < specs.len; i++) {
        uint8_t *row = specs.data + (size_t)i * 56;
        int64_t owner = cell64(row, 0);
        SPARSE_REQUIRE(owner >= 0 && owner < len);
        uint8_t *o = owners.data + (size_t)owner * 16;
        size_t slot = ((uint64_t)cell64(row, 32) & (uint64_t)(cap - 1)) * 4;
        live_set_word(row, 48, cell32(hash.data, slot));
        state_put32(hash.data, slot, i);''',
        '''    int64_t first = extend_owners ? state.before[T_C_specialization_rows].len : 0;
    if (!extend_hash) memset(hash.data, 0xff, (size_t)cap * 4);
    else state.extended_indexes |= 4;
    if (extend_owners && !extend_hash)
        fprintf(stderr, "LIVE_SPEC_OWNER_PREFIX %" PRId64 " %" PRId64 "\\n", first, prefix);
    memset(owners.data + (size_t)first * 16, 0xff, (size_t)(len - first) * 16);
    for (int64_t i = hash_start; i < specs.len; ++i) {
        uint8_t *row = specs.data + (size_t)i * 56;
        size_t slot = ((uint64_t)cell64(row, 32) & (uint64_t)(cap - 1)) * 4;
        live_set_word(row, 48, cell32(hash.data, slot));
        state_put32(hash.data, slot, i);
    }
    for (int64_t i = owner_start; i < specs.len; ++i) {
        uint8_t *row = specs.data + (size_t)i * 56;
        int64_t owner = cell64(row, 0);
        SPARSE_REQUIRE(owner >= 0 && owner < len);
        uint8_t *o = owners.data + (size_t)owner * 16;''')
args.output.write_text(s)
