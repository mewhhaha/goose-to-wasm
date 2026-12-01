#!/usr/bin/env python3
"""Attribute complete's packet time to its tables, index tails, and tags."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('static void pack_worker_table(GRef p_ref, GRef c_ref, size_t i) {',
        '''static bool profile_complete_pack;
static uint64_t pack_table_time[DELTA_TABLES], pack_tail_time;

static void pack_worker_table_inner(GRef p_ref, GRef c_ref, size_t i) {''')
replace('''typedef struct {
    GRef p, c;
    PacketWriter out;
} NodePack;''',
        '''static void pack_worker_table(GRef p, GRef c, size_t table) {
    uint64_t start = profile_complete_pack ? delta_ns() : 0;
    pack_worker_table_inner(p, c, table);
    if (profile_complete_pack) pack_table_time[table] = delta_ns() - start;
}

typedef struct {
    GRef p, c;
    PacketWriter out;
} NodePack;''')
replace('''    IndexTailEncoder *work = argument;
    DeltaProgram''',
        '''    uint64_t start = profile_complete_pack ? delta_ns() : 0;
    IndexTailEncoder *work = argument;
    DeltaProgram''')
replace('''    packet_writer = NULL;
    return NULL;
}

static void publish_encoded_indexes''',
        '''    if (profile_complete_pack) pack_tail_time = delta_ns() - start;
    packet_writer = NULL;
    return NULL;
}

static void publish_encoded_indexes''')
replace('''    native_shared->work_end = delta_ns();
    if (owned && independent_complete''',
        '''    native_shared->work_end = delta_ns();
    profile_complete_pack = stream_stage == 1 && stream_target == 1037136 &&
                            getenv("GOOSE_NATIVE_COMPLETE_PACK_PROFILE");
    if (owned && independent_complete''')
replace('''    packet_writer = &rest;
    for (size_t i''',
        '''    packet_writer = &rest;
    uint64_t before_tables = profile_complete_pack ? delta_ns() : 0;
    for (size_t i''')
replace('''    if (split) {
        SPARSE_REQUIRE(pthread_join(node_packer, NULL) == 0);''',
        '''    uint64_t after_tables = profile_complete_pack ? delta_ns() : 0;
    if (split) {
        SPARSE_REQUIRE(pthread_join(node_packer, NULL) == 0);''')
replace('''    if (async_index_tails) {
        SPARSE_REQUIRE(pthread_join(index_packer, NULL) == 0);''',
        '''    uint64_t before_indexes = profile_complete_pack ? delta_ns() : 0;
    if (async_index_tails) {
        SPARSE_REQUIRE(pthread_join(index_packer, NULL) == 0);''')
replace('''    if (pack_live_nodes) {
        native_shared->node_tags = rest.cursor;''',
        '''    uint64_t before_tags = profile_complete_pack ? delta_ns() : 0;
    if (pack_live_nodes) {
        native_shared->node_tags = rest.cursor;''')
replace('''    native_shared->pack_end = delta_ns();
    uint8_t ready=1;''',
        r'''    native_shared->pack_end = delta_ns();
    if (profile_complete_pack) {
        fprintf(stderr, "LIVE_COMPLETE_PACK_PHASES %" PRIu64 " %" PRIu64 " %" PRIu64
                        " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                before_tables - native_shared->work_end, after_tables - before_tables,
                before_indexes - after_tables, before_tags - before_indexes,
                native_shared->pack_end - before_tags, pack_tail_time);
        for (size_t table = 0; table < DELTA_TABLES; ++table) {
            const SparseDiff *diff = &native_shared->tables[table];
            fprintf(stderr, "LIVE_COMPLETE_PACK_TABLE %zu %" PRIu64 " %zu %zu\n",
                    table, pack_table_time[table], diff->count, diff->index_rows);
        }
    }
    uint8_t ready=1;''')
args.output.write_text(source)
