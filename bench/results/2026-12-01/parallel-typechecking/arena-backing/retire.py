#!/usr/bin/env python3
"""Retire arena-backed scratch after the checker frame restores its watermark."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


needle = """static void arena_map_region(GRegion *region) {"""
replace(needle, """static void arena_retire_scratch(void) {
    if (!arena_frozen || !getenv("GOOSE_NATIVE_LIVE_ARENA_RETIRE")) return;
    size_t count = 0, bytes = 0;
    for (size_t i = 0; i < arena_extent_count; ++i) {
        const ArenaExtent *e = &arena_extents[i];
        const GRegion *region = e->region;
        const ptrdiff_t slot = region - g_regions;
        if ((slot != 90 && slot != 101) || region->stack.top != region->base)
            continue;
        void *replaced = mmap(e->address, e->bytes, PROT_READ | PROT_WRITE,
                              MAP_PRIVATE | MAP_FIXED | MAP_ANONYMOUS, -1, 0);
        if (replaced != e->address) g_panic("cannot retire checker scratch");
        /* Match the native runtime's policy for the start of a region. */
        const uintptr_t base = (uintptr_t)region->base, start = (uintptr_t)e->address;
        if (start - base < ARENA_WINDOW) {
            size_t first = ARENA_WINDOW - (start - base);
            if (first > e->bytes) first = e->bytes;
            (void)madvise(e->address, first, MADV_NOHUGEPAGE);
        }
        ++count;
        bytes += e->bytes;
    }
    fprintf(stderr, "LIVE_ARENA_RETIRE %zu %zu\\n", count, bytes);
}

""" + needle)
replace("g_v30=g_fn154719(g_base+4,g_v24,g_v25,g_v26,g_v27,g_v28,g_v29);",
        "g_v30=g_fn154719(g_base+4,g_v24,g_v25,g_v26,g_v27,g_v28,g_v29);\narena_retire_scratch();")
args.output.write_text(source)
