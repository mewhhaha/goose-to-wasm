#!/usr/bin/env python3
"""Keep the launch mirror and make the attribute view honor its page plan."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace('static size_t dense_node_bytes;', '''static size_t dense_node_bytes;
static const uint8_t *dense_allowed_pages;
static unsigned dense_page_shift;

static GS_INLINE void dense_check_page(size_t offset) {
    if (!dense_allowed_pages || dense_allowed_pages[offset >> dense_page_shift]) return;
    fprintf(stderr, "LIVE_DENSE_MISSING_PAGE %zu\\n", offset >> dense_page_shift);
    _exit(96);
}''')
replace('    if (offset >= dense_node_bytes) return address + node_field;',
        '    if (offset >= dense_node_bytes) return address + node_field;\n    dense_check_page(offset);')
replace('''    g_t17 value;
    memcpy(&value, address, sizeof value);
    size_t offset = (uintptr_t)address - dense_node_base;
    if (offset < dense_node_bytes) {''', '''    g_t17 value;
    size_t offset = (uintptr_t)address - dense_node_base;
    if (offset < dense_node_bytes) dense_check_page(offset);
    memcpy(&value, address, sizeof value);
    if (offset < dense_node_bytes) {''')
replace('    dense_attributes[offset >> 6] = (DenseAttributes){value.f1,',
        '    dense_check_page(offset);\n    dense_attributes[offset >> 6] = (DenseAttributes){value.f1,')
anchor = '    if (offset < dense_node_bytes) {\n        size_t in_row = offset & 63;'
assert value.count(anchor) == 2
value = value.replace(anchor, '    if (offset < dense_node_bytes) {\n        dense_check_page(offset);\n        size_t in_row = offset & 63;')
replace('static void first_dense_begin(void) {', 'static void first_dense_begin(bool guarded) {')
replace('static void first_dense_begin(void);', 'static void first_dense_begin(bool guarded);')
replace('    SPARSE_REQUIRE(!first_worker_replica[T_P_nodes].keep && !node->mirror);',
        '''    const first_SparseReplica *replica = &first_worker_replica[T_P_nodes];
    SPARSE_REQUIRE(guarded == (replica->keep != NULL));
    if (guarded) SPARSE_REQUIRE(first_inherit_sparse);''')
replace('''    const g_t17 *rows = (const g_t17 *)node->array.data;
    for (size_t i = 0; i < count; ++i)
        dense_attributes[i] = (DenseAttributes){rows[i].f1, rows[i].f10, rows[i].f11, rows[i].f12};''',
        '''    const g_t17 *rows = (const g_t17 *)node->array.data;
    const size_t page_rows = first_native_page >> 6;
    const size_t pages = (count + page_rows - 1) / page_rows;
    if (guarded) SPARSE_REQUIRE(replica->pages == pages);
    dense_page_shift = (unsigned)__builtin_ctzll(first_native_page);
    dense_allowed_pages = guarded ? replica->keep : NULL;
    size_t initialized = 0;
    for (size_t page = 0; page < pages; ++page) {
        if (dense_allowed_pages && !dense_allowed_pages[page]) continue;
        size_t from = page * page_rows, after = from + page_rows;
        if (after > count) after = count;
        for (size_t i = from; i < after; ++i)
            dense_attributes[i] = (DenseAttributes){rows[i].f1, rows[i].f10, rows[i].f11, rows[i].f12};
        ++initialized;
    }
    if (guarded) fprintf(stderr, "LIVE_DENSE_GUARDED_INPUT %zu %zu\\n", initialized, pages);''')
replace('    dense_attributes = NULL;\n    dense_node_bytes = 0;',
        '    dense_attributes = NULL;\n    dense_allowed_pages = NULL;\n    dense_node_bytes = 0;')
replace('''    bool dense = layout && (!strcmp(layout, "materialize") || !strcmp(layout, "fused"));
    if (dense) first_dense_begin();''', '''    bool guarded = layout && !strcmp(layout, "guarded");
    bool dense = layout && (guarded || !strcmp(layout, "materialize") || !strcmp(layout, "fused"));
    if (dense) first_dense_begin(guarded);''')
replace('''static void first_pack_dense_nodes(const first_SparseBefore *before, first_SparseDiff *diff) {''',
        '''static void first_pack_dense_nodes(const first_SparseBefore *before, first_SparseDiff *diff,
                                   const uint64_t *page_flags) {''')
replace('''        const g_t17 *saved = (const g_t17 *)first_sparse_original_page(before, from / rows_per_page);
        syntax_pages += saved != NULL;''', '''        const size_t page = from / rows_per_page;
        if (dense_allowed_pages && !dense_allowed_pages[page]) continue;
        const g_t17 *saved = (const g_t17 *)first_sparse_original_page(before, page);
        if (page_flags && before->mirror && before->mirror[page] &&
            first_launch_mirror_original_page(page_flags[page])) saved = NULL;
        syntax_pages += saved != NULL;''')
replace('first_pack_dense_nodes(before, diff);', 'first_pack_dense_nodes(before, diff, page_flags);')
target.write_text(value)
