#!/usr/bin/env python3
"""Encode independent complete tables in disjoint packet ranges."""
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


replace('enum { NODE_FIELDS = 14, NODE_KIND = 2, NODE_AUX = 13 };',
        '''#if defined(__SSE2__)
#include <emmintrin.h>
static unsigned node_change_mask(const uint8_t *old, const uint8_t *row) {
    unsigned equal = 0;
    for (unsigned part = 0; part < 4; ++part) {
        __m128i a = _mm_loadu_si128((const __m128i_u *)(old + 16 * part));
        __m128i b = _mm_loadu_si128((const __m128i_u *)(row + 16 * part));
        equal |= (unsigned)_mm_movemask_ps(_mm_castsi128_ps(_mm_cmpeq_epi32(a, b))) << (4 * part);
    }
    const unsigned changed = equal ^ 0xffffu;
    return ((changed & 3u) != 0) | (((changed & 12u) != 0) << 1) | ((changed >> 2) & 0x3ffcu);
}
static bool vector_complete_records;
#endif

enum { NODE_FIELDS = 14, NODE_KIND = 2, NODE_AUX = 13 };''')
replace('''    size_t pos = 0, next = sizeof mask;
    for (size_t field = 0; field < NODE_FIELDS; ++field) {''',
        '''    size_t pos = 0, next = sizeof mask;
#if defined(__SSE2__)
    if (vector_complete_records) {
        const unsigned fields = node_change_mask(old, worker);
        mask = (uint16_t)fields;
        for (unsigned rem = fields; rem; rem &= rem - 1) {
            unsigned field = (unsigned)__builtin_ctz(rem);
            size_t width = sparse_node_width(field);
            size_t at = field < 2 ? field * 8 : 16 + (field - 2) * 4;
            memcpy(record + next, old + at, width);
            memcpy(record + next + width, worker + at, width);
            next += 2 * width;
        }
        pos = 64;
    } else
#endif
    for (size_t field = 0; field < NODE_FIELDS; ++field) {''')
replace('''/* Only independent, terminal checkpoints can announce their sealed tape''',
        r'''enum { PACK_LANES = 4 };
typedef struct {
    GRef p, c;
    unsigned lane;
    PacketWriter out;
} PackLane;

static unsigned table_pack_lane(size_t table) {
    switch (table) {
    case T_P_nodes: return 0;
    case T_C_root_nodes:
    case T_C_node_nonnegative:
    case T_C_return_root_lists: return 1;
    case T_P_symbols:
    case T_C_effect_lists:
    case T_C_reparse_body_tok:
    case T_C_binding_work: return 2;
    default: return 3;
    }
}

static void *pack_lane_tables(void *opaque) {
    PackLane *work = opaque;
    packet_writer = &work->out;
    for (size_t table = 0; table < DELTA_TABLES; ++table)
        if (table_pack_lane(table) == work->lane) pack_worker_table(work->p, work->c, table);
    packet_writer = NULL;
    return NULL;
}

typedef struct {
    GRef p, c;
    uint8_t *bytes;
    size_t nodes, syntax;
} WorkerTags;

static void fill_node_tags(OwnerRows rows, int64_t first, uint8_t *out) {
    for (int64_t index = first; index < rows.len; ++index) {
        LiveNode row;
        memcpy(&row, owner_row(rows, index, sizeof row), sizeof row);
        out[index - first] = live_node_tags(&row);
    }
}

static void *pack_worker_tags(void *opaque) {
    WorkerTags *tags = opaque;
    OwnerRows syntax = owner_table(tags->p, tags->c, T_C_syntax_nodes);
    const int64_t first = sparse_before[T_P_nodes].array.len;
    const int64_t syntax_first = sparse_before[T_C_syntax_nodes].array.len;
    SPARSE_REQUIRE(publish_nodes.len >= first && syntax.len >= syntax_first);
    tags->nodes = (size_t)(publish_nodes.len - first);
    tags->syntax = (size_t)(syntax.len - syntax_first);
    tags->bytes = malloc(tags->nodes + tags->syntax + 1);
    SPARSE_REQUIRE(tags->bytes);
    fill_node_tags(publish_nodes, first, tags->bytes);
    fill_node_tags(syntax, syntax_first, tags->bytes + tags->nodes);
    return NULL;
}

/* Only independent, terminal checkpoints can announce their sealed tape''')
# The stream state used by this experiment is selected before the worker forks.
replace('''    const size_t total_capacity = sizeof native_shared->data;
    // SparseExchange''',
        '''    const bool complete = three_checkpoints && stream_stage == 1 && stream_target == 1037136;
#if defined(__SSE2__)
    vector_complete_records = complete && getenv("GOOSE_NATIVE_COMPLETE_PACK_VECTOR");
#endif
    const bool sharded = complete && !worker_access_probe && p->P_jobs >= PACK_LANES &&
                         getenv("GOOSE_NATIVE_COMPLETE_PACK_SHARDS");
    const size_t total_capacity = sizeof native_shared->data;
    // SparseExchange''')
replace('''    pthread_t index_packer, node_packer;
    async_index_tails = publish_index_tails && p->P_jobs > 2 &&''',
        '''    pthread_t index_packer, node_packer, tag_packer, lane_threads[PACK_LANES - 1];
    WorkerTags tags = {.p = p_ref, .c = c_ref};
    PackLane lanes[PACK_LANES];
    bool parallel_tags = sharded && p->P_jobs >= PACK_LANES + 2 && pack_live_nodes && install_mode &&
                         pthread_create(&tag_packer, NULL, pack_worker_tags, &tags) == 0;
    async_index_tails = publish_index_tails && p->P_jobs > 2 &&
                         (!sharded || p->P_jobs > PACK_LANES) &&''')
replace('''    bool split = independent_complete && !prelude_only &&''',
        '''    bool split = !sharded && independent_complete && !prelude_only &&''')
replace('''    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        if (!split || i != T_P_nodes) pack_worker_table(p_ref, c_ref, i);
    }
    uint64_t after_tables = profile_complete_pack ? delta_ns() : 0;''',
        r'''    if (sharded) {
        // Each range has its own cursor. Readers locate individual tables by
        // offset, and the final lane keeps the two tag arrays contiguous.
        const size_t stride = total_capacity / PACK_LANES;
        SPARSE_REQUIRE(!rest.cursor);
        bool launched[PACK_LANES - 1];
        for (unsigned lane = 0; lane < PACK_LANES; ++lane)
            lanes[lane] = (PackLane){p_ref, c_ref, lane,
                {.cursor = lane * stride, .limit = (lane + 1) * stride}};
        for (unsigned lane = 0; lane < PACK_LANES - 1; ++lane)
            launched[lane] = pthread_create(&lane_threads[lane], NULL, pack_lane_tables, &lanes[lane]) == 0;
        for (unsigned lane = 0; lane < PACK_LANES - 1; ++lane)
            if (!launched[lane]) pack_lane_tables(&lanes[lane]);
        pack_lane_tables(&lanes[PACK_LANES - 1]);
        rest = lanes[PACK_LANES - 1].out;
        for (unsigned lane = 0; lane < PACK_LANES - 1; ++lane) {
            if (launched[lane]) SPARSE_REQUIRE(pthread_join(lane_threads[lane], NULL) == 0);
            PacketWriter *out = &lanes[lane].out;
            native_shared->pack_gap += (lane + 1) * stride - out->cursor;
            rest.changed += out->changed;
            rest.shared_bytes += out->shared_bytes;
            rest.tail_bytes += out->tail_bytes;
            rest.patch_pages += out->patch_pages;
        }
        packet_writer = &rest;
        fprintf(stderr, "LIVE_COMPLETE_PACK_SHARDS %d %d %d\n",
                PACK_LANES, async_index_tails, parallel_tags);
    } else {
        for (size_t i = 0; i < DELTA_TABLES; ++i) {
            if (!split || i != T_P_nodes) pack_worker_table(p_ref, c_ref, i);
        }
    }
    uint64_t after_tables = profile_complete_pack ? delta_ns() : 0;''')
replace('''    if (pack_live_nodes) {
        native_shared->node_tags = rest.cursor;''',
        '''    if (parallel_tags) {
        SPARSE_REQUIRE(pthread_join(tag_packer, NULL) == 0);
        native_shared->node_tags = sparse_copy(tags.bytes, tags.nodes);
        native_shared->syntax_tags = sparse_copy(tags.bytes + tags.nodes, tags.syntax);
        free(tags.bytes);
    } else {
    if (pack_live_nodes) {
        native_shared->node_tags = rest.cursor;''')
replace('''    native_shared->bytes = rest.cursor;
    native_shared->changed_rows = rest.changed;''',
        '''    }
    native_shared->bytes = rest.cursor;
    native_shared->changed_rows = rest.changed;''')
args.output.write_text(source)
