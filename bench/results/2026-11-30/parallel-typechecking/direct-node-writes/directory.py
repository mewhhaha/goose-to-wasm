#!/usr/bin/env python3
"""Translate node reads through a directory of original or private page bases."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('static unsigned char *node_overlay_data, *node_overlay_marked;',
        'static unsigned char *node_overlay_data, *node_overlay_marked;\n'
        'static uintptr_t *node_overlay_directory;')
replace('''    if (__builtin_expect(offset < node_overlay_bytes, 0) &&
        node_overlay_marked[offset / OVERLAY_PAGE]) {
        return node_overlay_data + offset;
    }''',
        '''    if (__builtin_expect(offset < node_overlay_bytes, 0)) {
        if (node_overlay_directory)
            return (unsigned char *)(node_overlay_directory[offset / OVERLAY_PAGE] + offset);
        if (node_overlay_marked[offset / OVERLAY_PAGE])
            return node_overlay_data + offset;
    }''')
replace('    node_overlay_marked[page] = 1;\n            node_overlay_count++;',
        '''    node_overlay_marked[page] = 1;
            if (node_overlay_directory) node_overlay_directory[page] = (uintptr_t)node_overlay_data;
            node_overlay_count++;''')
replace('    node_overlay_count = 0;\n    node_overlay_base = base;',
        '''    node_overlay_directory = NULL;
    if (getenv("GOOSE_NATIVE_NODE_DIRECTORY")) {
        size_t pages = bytes / OVERLAY_PAGE;
        node_overlay_directory = malloc(pages * sizeof *node_overlay_directory);
        SPARSE_REQUIRE(node_overlay_directory);
        for (size_t i = 0; i < pages; i++) node_overlay_directory[i] = base;
    }
    node_overlay_count = 0;
    node_overlay_base = base;''')
replace('    free(node_overlay_marked);\n    fprintf(stderr, "NATIVE_NODE_OVERLAY',
        '''    free(node_overlay_marked);
    free(node_overlay_directory);
    node_overlay_directory = NULL;
    fprintf(stderr, "NATIVE_NODE_OVERLAY''')
args.output.write_text(source)
