#!/usr/bin/env python3
"""Install the checked specialization rows and rebuild resized receiver indexes."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


replace("""        if (ordered_replay && replay_install && plan->receiver != 539876 &&
            !(plan->receiver == 524690 && getenv("GOOSE_ORDERED_REPLAY_TAGGED"))) continue;""",
        """        if (ordered_replay && replay_install && plan->receiver != 539876 &&
            !(plan->receiver == 524690 && getenv("GOOSE_ORDERED_REPLAY_TAGGED")) &&
            !(plan->receiver == 549756 && getenv("GOOSE_ORDERED_REPLAY_UNIQUENESS"))) continue;""")
replace("""    OwnerRows hash = owner_table(p, c, T_C_spec_hash_table);
    for (int64_t i = reverse_specs.first; i < specs.len; i++) {""",
        """    OwnerRows hash = owner_table(p, c, T_C_spec_hash_table);
    int64_t length = owners.len;
    for (int64_t i = reverse_specs.first; i < specs.len; i++) {
        int64_t decl = cell64(owner_row(specs, i, 56), 0);
        if (decl >= length) length = decl + 1;
    }
    if (length > owners.len) {
        SPARSE_REQUIRE(ordered_replay);
        uint8_t *rows = replay_grow(delta_ref(g_address(p), g_address(c), T_C_specialization_rows),
                                    16, length);
        memset(rows + (size_t)owners.len * 16, 0xff, (size_t)(length - owners.len) * 16);
        owners = owner_table(p, c, T_C_specialization_rows);
    }
    bool rebuild = hash.len <= 2 * specs.len;
    if (rebuild) {
        SPARSE_REQUIRE(ordered_replay);
        int64_t cap = hash.len;
        while (cap <= 2 * specs.len) cap *= 2;
        uint8_t *rows = replay_grow(delta_ref(g_address(p), g_address(c), T_C_spec_hash_table), 4, cap);
        memset(rows, 0xff, (size_t)cap * 4);
        hash = owner_table(p, c, T_C_spec_hash_table);
        for (int64_t i = 0; i < specs.len; i++) {
            uint8_t *row = (uint8_t *)owner_row(specs, i, 56);
            int32_t bucket = (uint64_t)cell64(row, 32) & (uint64_t)(cap - 1);
            live_set_word(row, 48, cell32(rows, (size_t)bucket * 4));
            state_put32(rows, (size_t)bucket * 4, i);
        }
    }
    for (int64_t i = reverse_specs.first; i < specs.len; i++) {""")
replace("""        SPARSE_REQUIRE(cell64(row, 48) == cell32(owner_row(hash, bucket, 4), 0));
        state_put32((uint8_t *)owner_row(hash, bucket, 4), 0, i);""",
        """        if (!rebuild) {
            SPARSE_REQUIRE(cell64(row, 48) == cell32(owner_row(hash, bucket, 4), 0));
            state_put32((uint8_t *)owner_row(hash, bucket, 4), 0, i);
        }""")
output.write_text(text)
