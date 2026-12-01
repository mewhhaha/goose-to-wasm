#!/usr/bin/env python3
"""Patch specialization owner links without copying their full node index."""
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
    source = source.replace(old, new)


point = "static void state_rebuild_spec_index(void);"
replace(point, """static void state_rebuild_spec_hash(StateRows specs, int64_t cap, int64_t start) {
    StateRows hash = state_size(T_C_spec_hash_table, 4, cap);
    if (!start) memset(hash.data, 0xff, (size_t)cap * 4);
    else state.extended_indexes |= 4;
    for (int64_t i = start; i < specs.len; ++i) {
        uint8_t *row = specs.data + (size_t)i * 56;
        size_t slot = ((uint64_t)cell64(row, 32) & (uint64_t)(cap - 1)) * 4;
        live_set_word(row, 48, cell32(hash.data, slot));
        state_put32(hash.data, slot, i);
    }
}

""" + point)
replace("    StateRows hash = state_size(T_C_spec_hash_table, 4, cap);\n    StateRows owners",
        "    state_rebuild_spec_hash(specs, cap, hash_start);\n    StateRows owners")
replace("""    if (!extend_hash) memset(hash.data, 0xff, (size_t)cap * 4);
    else state.extended_indexes |= 4;
""", "")
replace("""    for (int64_t i = hash_start; i < specs.len; ++i) {
        uint8_t *row = specs.data + (size_t)i * 56;
        size_t slot = ((uint64_t)cell64(row, 32) & (uint64_t)(cap - 1)) * 4;
        live_set_word(row, 48, cell32(hash.data, slot));
        state_put32(hash.data, slot, i);
    }
""", "")

point = "static void *direct_spec_job(void *unused) {"
replace(point, Path(__file__).with_name("owners.c").read_text() + "\n" + point)
replace("    state_rebuild_spec_index();\n    return NULL;",
        "    if (!direct_patchwise_active() || !direct_patch_spec_owners(specs, first))\n"
        "        state_rebuild_spec_index();\n    return NULL;")
args.output.write_text(source)
