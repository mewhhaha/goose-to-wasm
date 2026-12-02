#!/usr/bin/env python3
"""Reuse a prepared node mirror's writable view at the later launch."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


replace(
    "static size_t pair_image_pages;",
    """static size_t pair_image_pages;
static uint8_t *pair_image_view;
static size_t pair_image_view_bytes;""",
)
replace(
    "    if (pair_image_mode == 2) {",
    "    if (pair_image_mode >= 2) {",
)
replace(
    """        if (view == MAP_FAILED) return false;
        map = view;""",
    """        if (view == MAP_FAILED) return false;
        if (pair_image_mode == 4)
            (void)madvise(view, pair_image_pages * page, MADV_HUGEPAGE);
        map = view;""",
)
replace(
    """    if (map) SPARSE_REQUIRE(munmap(map, pair_image_pages * page) == 0);
    return ok && fields == EOF && !ferror(plan);""",
    """    ok = ok && fields == EOF && !ferror(plan);
    if (map) {
        size_t bytes = pair_image_pages * page;
        // The retained-view experiment has one table with every page prepared.
        bool retain = ok && pair_image_mode >= 3 &&
                      pair_image_tables[T_P_nodes].pages == pair_image_pages &&
                      *written == pair_image_pages &&
                      madvise(map, bytes, MADV_DONTFORK) == 0;
        if (retain) {
            pair_image_view = map;
            pair_image_view_bytes = bytes;
        } else SPARSE_REQUIRE(munmap(map, bytes) == 0);
    }
    return ok;""",
)
replace(
    """    if (pair_image_fd >= 0) {
        SPARSE_REQUIRE(close(pair_image_fd) == 0);""",
    """    if (pair_image_view) {
        SPARSE_REQUIRE(munmap(pair_image_view, pair_image_view_bytes) == 0);
        pair_image_view = NULL;
        pair_image_view_bytes = 0;
    }
    if (pair_image_fd >= 0) {
        SPARSE_REQUIRE(close(pair_image_fd) == 0);""",
)
replace(
    """    else if (!strcmp(mode, "touch")) pair_image_mode = 2;
    else return;""",
    """    else if (!strcmp(mode, "touch")) pair_image_mode = 2;
    else if (!strcmp(mode, "retain")) pair_image_mode = 3;
    else if (!strcmp(mode, "huge")) pair_image_mode = 4;
    else return;""",
)
replace(
    """static bool open_launch_mirror(void) {
    if (pair_image_use()) return true;""",
    r'''static void pair_image_adopt_view(void) {
    if (!pair_image_view) return;

    size_t cursor = 0, bytes = 0, count = 0;
    bool valid = true;
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        const InheritedHole *h = &inherited_holes[i];
        if (!h->populated || h->installed) continue;
        size_t start = (size_t)h->mirror_offset;
        if (h->table != T_P_nodes || start < cursor ||
            start > pair_image_view_bytes || h->bytes > pair_image_view_bytes - start) {
            valid = false;
            break;
        }
        cursor = start + h->bytes;
        bytes += h->bytes;
        ++count;
    }
    // Mapping is all-or-nothing. The memfd still works with the regular map path.
    if (!valid || !count || madvise(pair_image_view, pair_image_view_bytes, MADV_DOFORK) != 0) {
        SPARSE_REQUIRE(munmap(pair_image_view, pair_image_view_bytes) == 0);
    } else {
        cursor = 0;
        for (size_t i = 0; i < inherited_hole_count; ++i) {
            InheritedHole *h = &inherited_holes[i];
            if (!h->populated || h->installed) continue;
            size_t start = (size_t)h->mirror_offset;
            if (start > cursor)
                SPARSE_REQUIRE(munmap(pair_image_view + cursor, start - cursor) == 0);
            h->image = pair_image_view + start;
            cursor = start + h->bytes;
        }
        if (cursor < pair_image_view_bytes)
            SPARSE_REQUIRE(munmap(pair_image_view + cursor, pair_image_view_bytes - cursor) == 0);
        fprintf(stderr, "LIVE_PAIR_VIEW %zu %zu %d\n", count, bytes, pair_image_mode);
    }
    pair_image_view = NULL;
    pair_image_view_bytes = 0;
}

static bool open_launch_mirror(void) {
    if (pair_image_use()) {
        pair_image_adopt_view();
        return true;
    }''',
)
replace(
    """        if (h->populated) {
            int sharing = dual_snapshot ? MAP_PRIVATE : MAP_SHARED;""",
    """        if (h->populated && !h->image) {
            int sharing = dual_snapshot ? MAP_PRIVATE : MAP_SHARED;""",
)
args.output.write_text(source)
