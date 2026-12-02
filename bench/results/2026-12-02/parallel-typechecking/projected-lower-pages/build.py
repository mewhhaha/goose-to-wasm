#!/usr/bin/env python3
"""Detach selected lower-only input pages from the two-worker checkpoint."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def insert(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


anchor = 'static bool snapshot_plan(const char *path) {'
insert(anchor, Path(__file__).with_name('projection.c').read_text() + '\n' +
       'static bool snapshot_plan(const char *path, bool projected) {')
anchor = '''    while ((read = fscanf(file, "%u %zu %" SCNd64 " %" SCNd64 " %zu %zu",
                           &table, &pages, &rows, &width, &first, &end)) == 6) {'''
insert(anchor, '''    unsigned copy = 0;
    const char *format = projected ? "%u %zu %" SCNd64 " %" SCNd64 " %zu %zu %u" :
                                     "%u %zu %" SCNd64 " %" SCNd64 " %zu %zu";
    while ((read = fscanf(file, format, &table, &pages, &rows, &width, &first, &end, &copy)) == (projected ? 7 : 6)) {
        if (copy > 1 || (copy && projection_count == sizeof projection_ranges / sizeof *projection_ranges)) {
            valid = false;
            break;
        }''')
anchor = '''        snapshot_ranges[snapshot_range_count++] = (SnapshotRange){table, first, end};'''
insert(anchor, '''        if (copy) projection_ranges[projection_count++] = (SnapshotRange){table, first, end};
        if (snapshot_range_count) {
            SnapshotRange *previous = &snapshot_ranges[snapshot_range_count - 1];
            if (previous->table == table && previous->end == first) { previous->end = end; continue; }
        }
''' + anchor)
anchor = '    if (!valid) snapshot_range_count = 0;'
insert(anchor, '    if (!valid) snapshot_range_count = projection_count = 0;')
anchor = '''    if (omit && snapshot_plan(getenv("GOOSE_LOWER_COW_PLAN"))) {'''
insert(anchor, '''    const char *project = omit && strstr(lower_batch, "-project") ? getenv("GOOSE_LOWER_COW_PROJECT") : NULL;
    const bool packed = project && snapshot_plan(project, true) && projection_prepare();
    if (!packed) snapshot_range_count = projection_count = 0;
    if (omit && (packed || snapshot_plan(getenv("GOOSE_LOWER_COW_PLAN"), false))) {''')
anchor = '''                snapshot_parent_restore();
                snapshot_range_count = 0;
                break;'''
insert(anchor, '''                snapshot_parent_restore();
                snapshot_range_count = 0;
                projection_close();
                break;''')
anchor = 'static void snapshot_parent(pid_t child) {\n    snapshot_parent_restore();'
insert(anchor, anchor + '\n    projection_close();')
anchor = '''        if (lower_peer == 0) {
            g_fn145270(cut->base, p, c, LOWER);
            _exit(0);
        }
    }
    if (snapshot) {'''
insert(anchor, '''        if (lower_peer == 0) {
            if (projection_map()) g_fn145270(cut->base, p, c, LOWER);
            _exit(0);
        }
    }
    projection_close();
    if (snapshot) {''')
args.output.write_text(source)
