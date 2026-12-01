#!/usr/bin/env python3
"""Map preexisting arena pages into the private checker and its launch view."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('''    size_t extent_count, bytes, copied;
    const uint8_t *launch_bytes;''', '''    size_t extent_count, bytes, copied, borrowed;
    uint8_t *launch_bytes;''')
replace('static bool checkout_file(Checkout *task, int jobs) {', '''
static bool checkout_arena_overlap(const CheckoutExtent *extent, const ArenaExtent *arena,
                                   size_t *first, size_t *length, off_t *offset) {
    // A region slot may be reused. Match the live source span as well as the slot.
    if (arena->region != &g_regions[extent->slot]) return false;
    const uintptr_t base = (uintptr_t)extent->source;
    const uintptr_t begin = (uintptr_t)arena->address;
    const uintptr_t end = begin + arena->bytes;
    const uintptr_t low = begin > base ? begin : base;
    const uintptr_t limit = end < base + extent->bytes ? end : base + extent->bytes;
    if (low >= limit) return false;
    *first = low - base;
    *length = limit - low;
    *offset = arena->offset + (off_t)(low - begin);
    return true;
}

static bool checkout_needs_copy(const CheckoutExtent *extent, const uint8_t *borrowed, size_t page) {
    return !borrowed[page] && (page >= extent->guarded_pages || extent->keep[page]);
}

static bool checkout_map_backing(Checkout *task, const CheckoutExtent *extent, uint8_t *worker) {
    if (!arena_frozen) return true;
    for (size_t i = 0; i < arena_extent_count; i++) {
        size_t first, length;
        off_t offset;
        if (!checkout_arena_overlap(extent, &arena_extents[i], &first, &length, &offset)) continue;
        uint8_t *launch = task->launch_bytes + extent->offset + first;
        if (mmap(launch, length, PROT_READ, MAP_SHARED | MAP_FIXED, arena_fd, offset) != launch ||
            mmap(worker + first, length, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_FIXED, arena_fd, offset) != worker + first)
            return false;
        // Both views are private to the checkout; holes stay guarded in the worker.
        for (size_t page = first / native_page; page < (first + length) / native_page; page++)
            if (page >= extent->guarded_pages || extent->keep[page]) task->borrowed += native_page;
    }
    return true;
}

static bool checkout_file(Checkout *task, int jobs) {''')
replace('''    SPARSE_REQUIRE(copy.blocks);
    for (size_t i = 0; i < task->extent_count; i++) {''', '''    uint8_t *borrowed = calloc(task->bytes / native_page, 1);
    SPARSE_REQUIRE(copy.blocks && borrowed);
    for (size_t i = 0; i < task->extent_count; i++) {''')
replace('''        const CheckoutExtent *extent = &task->extents[i];
        for (size_t offset = 0; offset < extent->bytes;) {
            size_t page = offset / native_page;
            if (page < extent->guarded_pages && !extent->keep[page]) {''', '''        const CheckoutExtent *extent = &task->extents[i];
        uint8_t *from_backing = borrowed + extent->offset / native_page;
        for (size_t j = 0; arena_frozen && j < arena_extent_count; j++) {
            size_t first, length;
            off_t offset;
            if (checkout_arena_overlap(extent, &arena_extents[j], &first, &length, &offset))
                memset(from_backing + first / native_page, 1, length / native_page);
        }
        for (size_t offset = 0; offset < extent->bytes;) {
            size_t page = offset / native_page;
            if (!checkout_needs_copy(extent, from_backing, page)) {''')
replace('''                if (next < extent->guarded_pages && !extent->keep[next]) break;''', '''                if (!checkout_needs_copy(extent, from_backing, next)) break;''')
replace('''    free(copy.blocks);
    SPARSE_REQUIRE(munmap(dest, task->bytes) == 0);''', '''    free(copy.blocks);
    free(borrowed);
    SPARSE_REQUIRE(munmap(dest, task->bytes) == 0);''')
replace('''                  MAP_PRIVATE | MAP_FIXED, fd, (off_t)extent->offset) == base;
        for (size_t page''', '''                  MAP_PRIVATE | MAP_FIXED, fd, (off_t)extent->offset) == base;
        ok = ok && checkout_map_backing(task, extent, base);
        for (size_t page''')
replace('''            checkout_mode = checkout_start(base, p, c, look_state.callee, check);''', '''            arena_make_private();
            checkout_mode = checkout_start(base, p, c, look_state.callee, check);
            if (checkout_mode && arena_frozen)
                fprintf(stderr, "LIVE_CHECKOUT_BORROWED %zu\\n", checkout.borrowed);''')
args.output.write_text(source)
