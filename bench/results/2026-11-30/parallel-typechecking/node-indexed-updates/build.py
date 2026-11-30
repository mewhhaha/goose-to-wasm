#!/usr/bin/env python3
"""Buffer coordinator writes in packed, node-indexed rows."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()
here = Path(__file__).resolve().parent


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


mark = 'static GS_INLINE unsigned char *node_overlay_read(GRef ref) {'
replace(mark, (here / 'rows.c').read_text() + '\n' + mark)
replace('''    if (__builtin_expect(offset < node_overlay_bytes, 0)) {
        if (node_overlay_directory)''',
        '''    if (__builtin_expect(offset < node_overlay_bytes, 0)) {
        if (node_row_order) return node_row_read(ref, offset);
        if (node_overlay_directory)''')
replace('''    if (__builtin_expect(offset < node_overlay_bytes, 0)) {
        size_t page = offset / OVERLAY_PAGE;''',
        '''    if (__builtin_expect(offset < node_overlay_bytes, 0)) {
        if (node_row_order) return node_row_write(ref, offset);
        size_t page = offset / OVERLAY_PAGE;''')
mark = 'static void node_overlay_start(const SparseBefore *before) {'
replace(mark, (here / 'row-runtime.c').read_text() + '\n' + mark)
replace('    node_overlay_marked = calloc(bytes / OVERLAY_PAGE, 1);',
        '    bool private_rows = node_rows_open(bytes);\n'
        '    if (!private_rows) node_overlay_marked = calloc(bytes / OVERLAY_PAGE, 1);')
replace('SPARSE_REQUIRE(node_overlay_marked && node_overlay_data != MAP_FAILED);',
        'SPARSE_REQUIRE((private_rows || node_overlay_marked) && node_overlay_data != MAP_FAILED);')
replace('    if (getenv("GOOSE_NATIVE_NODE_DIRECTORY")) {',
        '    if (!private_rows && getenv("GOOSE_NATIVE_NODE_DIRECTORY")) {')
replace('    for (size_t i = 0; i < bytes / OVERLAY_PAGE; i++) {\n        if (!node_overlay_marked[i]) continue;',
        '''    if (node_row_order) {
        node_rows_flush(base);
        SPARSE_REQUIRE(munmap(node_overlay_data, bytes) == 0);
        return;
    }
    for (size_t i = 0; i < bytes / OVERLAY_PAGE; i++) {
        if (!node_overlay_marked[i]) continue;''')
args.output.write_text(source)
