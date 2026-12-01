#!/usr/bin/env python3
"""Publish worker-owned positions of node mutations that may need aliasing."""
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


replace('    size_t node_tags, syntax_tags;', '''    size_t node_tags, syntax_tags;
    size_t node_directory_at[3], node_directory_size[3];
    bool node_directory_ready;''')

# The worker and coordinator must agree on the compact record layout.
start = source.index('static size_t rewrite_field_offset(')
end = source.index('static void live_rewrite_aliases_selective(', start)
decoder = source[start:end]
replace(decoder, '')
replace('static void pack_worker_table(GRef p, GRef c, size_t table) {', decoder + r'''enum {
    NODE_DIRECTORY_SYMBOL, NODE_DIRECTORY_SCOPE, NODE_DIRECTORY_LINK, NODE_DIRECTORY_COUNT,
    NODE_LINK_FIELDS = ((1U << (LF_THIRD + 1)) - 1) & ~((1U << LF_FIRST) - 1),
};

typedef struct {
    uint32_t *positions;
    size_t count[NODE_DIRECTORY_COUNT], stride;
} NodeDirectory;

static bool node_append_id(int domain, int32_t id) {
    return id >= owned->base[domain] && id < owned->side[WORKER].lengths[domain];
}

static bool node_link_candidate(unsigned fields, const uint8_t *row) {
    unsigned links = fields & NODE_LINK_FIELDS;
    while (links) {
        unsigned field = (unsigned)__builtin_ctz(links);
        links &= links - 1;
        if (node_append_id(O_NODES, cell32(row + rewrite_field_offset(fields, field), 4)))
            return true;
    }
    if (fields & (1U << LF_AUX)) {
        const uint8_t *pair = row + rewrite_field_offset(fields, LF_AUX);
        return !pair[8] && node_append_id(O_NODES, cell32(pair, 4));
    }
    return false;
}

static NodeDirectory build_node_directory(void) {
    const SparseDiff *delta = &native_shared->tables[T_P_nodes];
    SPARSE_REQUIRE(delta->count >= 0 && delta->mutations <= delta->appended &&
                   delta->appended <= SPARSE_CAP &&
                   (uint64_t)delta->count <= SIZE_MAX / (NODE_DIRECTORY_COUNT * sizeof(uint32_t)));
    const uint8_t *base = native_shared->data + delta->mutations;
    const uint8_t *end = native_shared->data + delta->appended;
    const uint8_t *cursor = base;
    NodeDirectory directory = {.stride = (size_t)delta->count};
    directory.positions = malloc((directory.stride * NODE_DIRECTORY_COUNT + 1) * sizeof(uint32_t));
    SPARSE_REQUIRE(directory.positions);
    for (size_t i = 0; i < directory.stride; ++i) {
        uint32_t offset = (uint32_t)(cursor - base), node;
        unsigned fields;
        const uint8_t *row = scan_rewrite_fields(&cursor, end, &fields, &node);
        uint16_t mask;
        memcpy(&mask, row - 2, sizeof mask);
        if ((mask & (LF_NODE_SYMBOL | (1U << LF_SYMBOL))) == (1U << LF_SYMBOL) &&
            node_append_id(O_SYMBOLS, cell32(row + rewrite_field_offset(fields, LF_SYMBOL), 4)))
            directory.positions[directory.count[NODE_DIRECTORY_SYMBOL]++] = offset;
        if (fields & (1U << LF_SCOPE)) {
            const uint8_t *pair = row + rewrite_field_offset(fields, LF_SCOPE);
            if (cell32(pair, 0) == -1 && node_append_id(O_SCOPES, cell32(pair, 4)))
                directory.positions[directory.stride + directory.count[NODE_DIRECTORY_SCOPE]++] = offset;
        }
        if (node_link_candidate(fields, row))
            directory.positions[2 * directory.stride + directory.count[NODE_DIRECTORY_LINK]++] = offset;
    }
    SPARSE_REQUIRE(cursor == end);
    return directory;
}

static void report_node_directory(const char *where, const NodeDirectory *directory, uint64_t start) {
    fprintf(stderr, "LIVE_NODE_DIRECTORY %d %s %zu %zu %zu %zu %" PRIu64 "\n",
            stream_stage, where, directory->stride, directory->count[0], directory->count[1],
            directory->count[2], delta_ns() - start);
}

static void publish_node_directory(void) {
    uint64_t start = delta_ns();
    NodeDirectory directory = build_node_directory();
    size_t bytes = 0;
    for (size_t i = 0; i < NODE_DIRECTORY_COUNT; ++i)
        bytes += directory.count[i] * sizeof(uint32_t);
    if (bytes <= packet_writer->limit - packet_writer->cursor) {
        for (size_t i = 0; i < NODE_DIRECTORY_COUNT; ++i) {
            native_shared->node_directory_at[i] =
                sparse_copy(directory.positions + i * directory.stride,
                            directory.count[i] * sizeof(uint32_t));
            native_shared->node_directory_size[i] = directory.count[i];
        }
        native_shared->node_directory_ready = true;
        report_node_directory("worker", &directory, start);
    }
    free(directory.positions);
}

static void pack_worker_table(GRef p, GRef c, size_t table) {''')
# Every node packet is sealed before this step. The worker's ownership
# lengths are available here only for the early-ownership checkpoints.
replace('''    uint64_t before_indexes = profile_complete_pack ? delta_ns() : 0;
    if (async_index_tails) {''', '''    native_shared->node_directory_ready = false;
    const char *directory = getenv("GOOSE_JOIN_NODE_DIRECTORY");
    if (directory && !strcmp(directory, "worker") && owned && pack_live_nodes &&
        install_mode && compact_nodes) {
        // Only the writer reads this slot. An early ownership reader can
        // consume the already-sealed tape, independently of these rows.
        publish_node_directory();
    }

    uint64_t before_indexes = profile_complete_pack ? delta_ns() : 0;
    if (async_index_tails) {''')

# The worker may encode its packet before sealing its ownership tape. Use
# the already-sealed table lengths instead of depending on publication order.
replace('''    return id >= owned->base[domain] && id < owned->side[WORKER].lengths[domain];''',
        '''    return id >= owned->base[domain] && id < native_shared->tables[own_table[domain]].worker_len;''')

replace('static void live_declaration_aliases(GRef p, GRef c, bool functions) {', r'''static NodeDirectory coordinator_node_directory;

typedef struct {
    const uint8_t *base, *cursor, *end, *index;
    size_t count, next;
} NodeMutationRows;

static NodeMutationRows node_mutation_rows(int group) {
    const SparseDiff *delta = &native_shared->tables[T_P_nodes];
    const uint8_t *base = native_shared->data + delta->mutations;
    NodeMutationRows rows = {
        .base = base, .cursor = base, .end = native_shared->data + delta->appended,
        .count = (size_t)delta->count,
    };
    if (native_shared->node_directory_ready) {
        size_t at = native_shared->node_directory_at[group];
        size_t count = native_shared->node_directory_size[group];
        SPARSE_REQUIRE(at <= native_shared->bytes && count <= rows.count &&
                       count <= (native_shared->bytes - at) / sizeof(uint32_t));
        rows.index = native_shared->data + at;
        rows.count = count;
    } else if (coordinator_node_directory.positions) {
        rows.index = (const uint8_t *)(coordinator_node_directory.positions +
                                      (size_t)group * coordinator_node_directory.stride);
        rows.count = coordinator_node_directory.count[group];
    }
    return rows;
}

static const uint8_t *node_mutation_next(NodeMutationRows *rows) {
    if (rows->next == rows->count) {
        SPARSE_REQUIRE(rows->index || rows->cursor == rows->end);
        return NULL;
    }
    if (rows->index) {
        uint32_t offset;
        memcpy(&offset, rows->index + rows->next * sizeof offset, sizeof offset);
        SPARSE_REQUIRE(offset < (size_t)(rows->end - rows->base));
        rows->cursor = rows->base + offset;
    }
    ++rows->next;
    return rows->cursor;
}

static void live_declaration_aliases(GRef p, GRef c, bool functions) {''')
for function, end_marker, group in (
        ('live_declaration_aliases', '/* Use the common syntax prefix', 'SYMBOL'),
        ('live_scope_aliases', '/* Pair a fully identified child', 'SCOPE')):
    start = source.index(f'static void {function}(')
    end = source.index(end_marker, start)
    old = source[start:end]
    body = old.replace('''    const SparseDiff *delta = &native_shared->tables[T_P_nodes];
    const uint8_t *data = native_shared->data + delta->mutations;
    const uint8_t *end = native_shared->data + delta->appended;''',
                       f'    NodeMutationRows rows = node_mutation_rows(NODE_DIRECTORY_{group});')
    body = body.replace('''    for (int64_t i = 0; i < delta->count; i++) {
        SPARSE_REQUIRE(end - data >= 6);''',
                        '''    const uint8_t *data;
    while ((data = node_mutation_next(&rows))) {
        SPARSE_REQUIRE(rows.end - data >= 6);''')
    body = body.replace('(size_t)(end - data)', '(size_t)(rows.end - data)')
    anchor = '        int32_t canonical = '
    body = body.replace(anchor, '        rows.cursor = data;\n' + anchor)
    body = body.replace('    SPARSE_REQUIRE(data == end);\n', '')
    assert body != old and 'delta->' not in body and body.count('rows.cursor = data;') == 1
    replace(old, body)

start = source.index('static void live_rewrite_aliases_selective(')
end = source.index('static void live_rewrite_aliases(', start)
old = source[start:end]
body = old.replace('''    const SparseDiff *delta = &native_shared->tables[T_P_nodes];
    const uint8_t *base = native_shared->data + delta->mutations;
    const uint8_t *end = native_shared->data + delta->appended;
''', '')
body = body.replace('''    enum { LINKS = ((1U << (LF_THIRD + 1)) - 1) & ~((1U << LF_FIRST) - 1) };
    const unsigned eligible = LINKS''', '    const unsigned eligible = NODE_LINK_FIELDS')
body = body.replace('''        const uint8_t *cursor = base;
        for (int64_t i = 0; i < delta->count; ++i) {
            unsigned bits;
            uint32_t node;
            const uint8_t *data = scan_rewrite_fields(&cursor, end, &bits, &node);''',
                    '''        NodeMutationRows rows = node_mutation_rows(NODE_DIRECTORY_LINK);
        while (node_mutation_next(&rows)) {
            unsigned bits;
            uint32_t node;
            const uint8_t *data = scan_rewrite_fields(&rows.cursor, rows.end, &bits, &node);''')
body = body.replace('        SPARSE_REQUIRE(cursor == end);\n', '')
assert body != old and 'delta->' not in body
replace(old, body)

replace('''    size_t stored = live_interned_types(p, c, types_used);
    live_declaration_aliases''', '''    size_t stored = live_interned_types(p, c, types_used);
    const char *directory = getenv("GOOSE_JOIN_NODE_DIRECTORY");
    if (directory && !strcmp(directory, "coordinator")) {
        uint64_t start = delta_ns();
        coordinator_node_directory = build_node_directory();
        report_node_directory("coordinator", &coordinator_node_directory, start);
    }
    live_declaration_aliases''')
replace('''        live_declaration_aliases(p, c, true);
    if ((ordered_prelude_mode''', '''        live_declaration_aliases(p, c, true);
    free(coordinator_node_directory.positions);
    coordinator_node_directory = (NodeDirectory){0};
    if ((ordered_prelude_mode''')
args.output.write_text(source)
