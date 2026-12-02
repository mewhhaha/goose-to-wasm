#!/usr/bin/env python3
"""Preserve whole node huge pages through the staggered worker forks."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
study = Path(__file__).resolve().parent


def insert(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


anchor = 'static bool snapshot_plan(const char *path) {'
projection = (study.parent / 'projected-lower-pages' / 'projection.c').read_text()
windows = (study / 'node-windows.c').read_text()
insert(anchor, projection + '\n' + windows + '\n' + anchor)
anchor = '''    if (snapshot_tracking || omit || wipe) snapshot_layout(p, c, snapshot_tracking);'''
insert(anchor, anchor + '''
    if (omit && getenv("GOOSE_LOWER_NODE_LAYOUT")) {
        const SnapshotTable *node = &snapshot_tables[T_P_nodes];
        fprintf(stderr, "LOWER_NODE_LAYOUT %d %zu %zu %" PRId64 " %" PRId64 " %zu\\n",
                staggered_lower, snapshot_page, node->pages, node->rows, node->width, node->base % NODE_WINDOW);
    }''')
anchor = '''    if (omit && snapshot_plan(getenv(path))) {
        const uint64_t began = delta_ns();'''
insert(anchor, '''    if (omit && snapshot_plan(getenv(path))) {
        if (staggered() && strstr(lower_batch, "-pmd")) {
            const char *node_path = staggered_lower ? "GOOSE_LOWER_LATE_NODE_PLAN" : "GOOSE_LOWER_EARLY_NODE_PLAN";
            snapshot_node_windows(getenv(node_path));
        }
        const uint64_t began = delta_ns();''')
anchor = '''                snapshot_parent_restore();
                snapshot_range_count = 0;
                break;'''
insert(anchor, '''                snapshot_parent_restore();
                snapshot_range_count = 0;
                projection_close();
                break;''')
anchor = '''static void snapshot_parent(pid_t child) {
    snapshot_parent_restore();'''
insert(anchor, anchor + '''
    projection_close();
    projection_count = 0;''')
anchor = '''    if (snapshot) snapshot_child();
    first_owned = NULL;'''
insert(anchor, '''    if (snapshot) {
        snapshot_child();
        if (!projection_map()) _exit(0);
    }
    first_owned = NULL;''')
args.output.write_text(source)
