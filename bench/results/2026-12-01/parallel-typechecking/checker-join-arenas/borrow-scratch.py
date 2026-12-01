#!/usr/bin/env python3
"""Borrow backed scratch ranges while keeping durable coordinator tables anonymous."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()

    def update(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    update('''        if (!h->populated) continue;
        SPARSE_REQUIRE(h->bytes <= INT64_MAX - bytes);''',
           '''        if (!h->populated || h->installed) continue;
        SPARSE_REQUIRE(h->bytes <= INT64_MAX - bytes);''')
    update('''        InheritedHole *h = &inherited_holes[i];
        void *view = h->populated ?''',
           '''        InheritedHole *h = &inherited_holes[i];
        if (h->installed) continue;
        void *view = h->populated ?''')
    update('''        if (!h->populated) continue;
        if (hybrid_worker) {''',
           '''        if (!h->populated || h->installed) continue;
        if (hybrid_worker) {''')
    update('''        if (!h->populated) continue;
        size_t pages = h->bytes / native_page;''',
           '''        if (!h->populated || h->installed) continue;
        size_t pages = h->bytes / native_page;''')
    update('''static bool stage_hybrid_windows(int64_t jobs, uint64_t start) {''',
           '''static bool borrow_scratch_windows(size_t *copied) {
    if (!arena_frozen || arena_fd < 0) return false;
    size_t count = 0, bytes = 0;
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        InheritedHole *h = &inherited_holes[i];
        const ArenaExtent *e = arena_extent_for(h);
        if (!e) continue;
        off_t offset = e->offset + (off_t)((uintptr_t)h->address - (uintptr_t)e->address);
        void *view = mmap(NULL, h->bytes, PROT_READ, MAP_SHARED, arena_fd, offset);
        if (view == MAP_FAILED) return false;
        // The writable file view is already in place. Only copied ranges
        // need an additional mapping in the child.
        h->image = view;
        size_t pages = h->bytes / native_page;
        for (size_t j = 0; j < pages; ++j) *copied -= h->keep[j] != 0;
        memset((uint8_t *)h->keep, 1, pages);
        h->populated = h->installed = true;
        count++;
        bytes += h->bytes;
    }
    fprintf(stderr, "LIVE_ARENA_PARTIAL %zu %zu\\n", count, bytes);
    return count > 0;
}

static bool stage_hybrid_windows(int64_t jobs, uint64_t start) {''')
    update('''    if (mirror && !open_launch_mirror()) return false;
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        InheritedHole *h = &inherited_holes[i];
        if (hybrid_worker && h->populated) continue;''',
           '''    if (mirror && getenv("GOOSE_JOIN_BORROW_SCRATCH") && !borrow_scratch_windows(&copied))
        return false;
    if (mirror && !open_launch_mirror()) return false;
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        InheritedHole *h = &inherited_holes[i];
        if (h->installed || (hybrid_worker && h->populated)) continue;''')
    args.output.write_text(source)


if __name__ == '__main__':
    main()
