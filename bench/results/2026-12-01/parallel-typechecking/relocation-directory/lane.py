#!/usr/bin/env python3
"""Build the directory in the node encoder while other tables are written."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('''static bool node_append_id(int domain, int32_t id) {
    return id >= owned->base[domain] && id < native_shared->tables[own_table[domain]].worker_len;
}''', '''static bool node_append_id(int domain, int32_t id) {
    // Candidate discovery needs only the common launch lengths. Each alias
    // consumer still validates the complete upper bound after mapping.
    return id >= owned->base[domain];
}''')
replace('''static void pack_worker_table(GRef p, GRef c, size_t table) {
    uint64_t start = profile_complete_pack ? delta_ns() : 0;
    pack_worker_table_inner(p, c, table);
    if (profile_complete_pack) pack_table_time[table] = delta_ns() - start;
}''', '''static bool encode_node_directory;

static void pack_worker_table(GRef p, GRef c, size_t table) {
    uint64_t start = profile_complete_pack ? delta_ns() : 0;
    pack_worker_table_inner(p, c, table);
    if (encode_node_directory && table == T_P_nodes)
        publish_node_directory();
    if (profile_complete_pack) pack_table_time[table] = delta_ns() - start;
}''')
replace('''    native_shared->node_directory_ready = false;
    const char *directory = getenv("GOOSE_JOIN_NODE_DIRECTORY");
    if (directory && !strcmp(directory, "worker") && owned && pack_live_nodes &&
        install_mode && compact_nodes) {
        // Only the writer reads this slot. An early ownership reader can
        // consume the already-sealed tape, independently of these rows.
        publish_node_directory();
    }

    uint64_t before_indexes''', '''    uint64_t before_indexes''')
replace('''    const size_t total_capacity = sizeof native_shared->data;
    // SparseExchange''', '''    // Publish the directory in the node encoder's stripe. The ownership
    // signal covers only the tape; the final packet signal covers the index.
    native_shared->node_directory_ready = false;
    const char *directory = getenv("GOOSE_JOIN_NODE_DIRECTORY");
    encode_node_directory = directory && !strcmp(directory, "worker") &&
                            owned && pack_live_nodes && install_mode && compact_nodes;

    const size_t total_capacity = sizeof native_shared->data;
    // SparseExchange''')
args.output.write_text(source)
