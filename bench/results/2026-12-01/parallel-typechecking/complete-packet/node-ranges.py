#!/usr/bin/env python3
"""Partition complete's hot mutation scan without altering record order."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()

first = source.index('    size_t next = 0;\n    size_t width = (size_t)diff->width;',
                     source.index('static void pack_worker_table_inner('))
stop = source.index('    if (policy == SPARSE_ROWS) {\n        diff->appended', first)
scanner = source[first:stop]
cut = scanner.index('    if (page_flags) {\n        fprintf(')
loop = scanner[:cut]
loop = loop.replace(
    '''    uint64_t *page_flags = launch_mirror_pagemap(before);
    const bool validate_flags = page_flags && getenv("GOOSE_NATIVE_LAUNCH_MIRROR_VALIDATE_PAGES");
''', '', 1)
loop = loop.replace('page = before->first; page < before->limit', 'page = first_page; page < last_page', 1)
source = source[:first] + r'''    const size_t width = (size_t)diff->width;
    uint64_t *page_flags = launch_mirror_pagemap(before);
    const bool validate_flags = page_flags && getenv("GOOSE_NATIVE_LAUNCH_MIRROR_VALIDATE_PAGES");
    size_t file_pages = 0;
    if (!pack_complete_node_ranges(i, before, array, policy, diff, page_flags,
                                   validate_flags, &file_pages)) {
        file_pages = pack_mutation_range(i, before, array, policy, diff, page_flags,
                                         validate_flags, before->first, before->limit);
    }
    if (page_flags) {
        fprintf(stderr, "LIVE_LAUNCH_MIRROR_FILE_PAGES %zu %zu\n", i, file_pages);
        free(page_flags);
    }
''' + source[stop:]
needle = 'static void pack_worker_table_inner(GRef p_ref, GRef c_ref, size_t i) {'
assert source.count(needle) == 1
source = source.replace(needle, '''static bool parallel_complete_nodes;

static size_t pack_mutation_range(size_t i, const SparseBefore *before, GArray array,
                                  int policy, SparseDiff *diff, const uint64_t *page_flags,
                                  bool validate_flags, uintptr_t first_page, uintptr_t last_page) {
''' + loop + '''    return file_pages;
}

''' + r'''enum { NODE_RANGES = 3, NODE_RANGE_CAP = 24 * 1024 * 1024 };
typedef struct {
    const SparseBefore *before;
    GArray array;
    const uint64_t *flags;
    uintptr_t first, last;
    SparseDiff diff;
    PacketWriter out;
    bool validate_flags;
    size_t file_pages;
} NodeRange;

static void *pack_one_node_range(void *opaque) {
    NodeRange *part = opaque;
    part->out.limit = NODE_RANGE_CAP;
    part->out.temporary = malloc(part->out.limit);
    SPARSE_REQUIRE(part->out.temporary);
    packet_writer = &part->out;
    part->file_pages = pack_mutation_range(T_P_nodes, part->before, part->array,
                                          SPARSE_ROWS, &part->diff, part->flags,
                                          part->validate_flags, part->first, part->last);
    packet_writer = NULL;
    return NULL;
}

static bool node_page_may_change(const SparseBefore *before, const uint64_t *flags, size_t page) {
    if (!sparse_original_page(before, page)) return false;
    return !(before->mirror && before->mirror[page] && flags &&
             launch_mirror_original_page(flags[page]));
}

static bool pack_complete_node_ranges(size_t table, const SparseBefore *before, GArray array,
                                      int policy, SparseDiff *diff, const uint64_t *flags,
                                      bool validate_flags, size_t *file_pages) {
    if (!parallel_complete_nodes || table != T_P_nodes || policy != SPARSE_ROWS ||
        capture_node_anchors || before->first != (uintptr_t)array.data || diff->width != 64 ||
        native_page % 64 != 0)
        return false;
    const size_t pages = (before->limit - before->first) / native_page;
    size_t candidates = 0;
    for (size_t page = 0; page < pages; ++page)
        candidates += node_page_may_change(before, flags, page);
    if (candidates < NODE_RANGES) return false;

    uintptr_t cuts[NODE_RANGES + 1] = {before->first};
    cuts[NODE_RANGES] = before->limit;
    size_t seen = 0, cut = 1;
    for (size_t page = 0; page < pages && cut < NODE_RANGES; ++page) {
        if (!node_page_may_change(before, flags, page)) continue;
        if (seen == cut * candidates / NODE_RANGES)
            cuts[cut++] = before->first + page * native_page;
        ++seen;
    }
    SPARSE_REQUIRE(cut == NODE_RANGES);
    PacketWriter *parent = packet_writer;
    NodeRange parts[NODE_RANGES];
    pthread_t workers[NODE_RANGES - 1];
    bool launched[NODE_RANGES - 1];
    for (size_t i = 0; i < NODE_RANGES; ++i)
        parts[i] = (NodeRange){before, array, flags, cuts[i], cuts[i + 1],
            {.width = diff->width}, {0}, validate_flags, 0};
    for (size_t i = 0; i < NODE_RANGES - 1; ++i)
        launched[i] = pthread_create(&workers[i], NULL, pack_one_node_range, &parts[i]) == 0;
    for (size_t i = 0; i < NODE_RANGES - 1; ++i)
        if (!launched[i]) pack_one_node_range(&parts[i]);
    pack_one_node_range(&parts[NODE_RANGES - 1]);
    packet_writer = parent;
    for (size_t i = 0; i < NODE_RANGES; ++i) {
        if (i < NODE_RANGES - 1 && launched[i]) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
        const NodeRange *part = &parts[i];
        sparse_copy(part->out.temporary, part->out.cursor);
        free(part->out.temporary);
        diff->count += part->diff.count;
        parent->changed += part->out.changed;
        *file_pages += part->file_pages;
    }
    fprintf(stderr, "LIVE_COMPLETE_NODE_RANGES %d %zu\n", NODE_RANGES, candidates);
    return true;
}

''' + needle, 1)
needle = '                         getenv("GOOSE_NATIVE_COMPLETE_PACK_SHARDS");'
assert source.count(needle) == 1
source = source.replace(needle, needle + '''
    parallel_complete_nodes = sharded && p->P_jobs >= 8 &&
                              getenv("GOOSE_NATIVE_COMPLETE_PACK_ROWS");
''', 1)
args.output.write_text(source)
