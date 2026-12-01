#!/usr/bin/env python3
"""Prepare the existing sealed compile checkpoint before ordered launch."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


entry = 'G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,g_t1515 g_s9539,g_t5 g_s9540) {'
replace(entry, 'static void checkout_prime_start(void);\n' + entry +
        '\nif (g_s9540 == 177 && getenv("GOOSE_COMPILE_PRIVATE_PRIME_AT_ENTRY")) checkout_prime_start();')
replace('    g_initialize();g_fn3(g_global_regions);',
        '    g_initialize();\n'
        '    if (!getenv("GOOSE_COMPILE_PRIVATE_PRIME_AT_ENTRY")) checkout_prime_start();\n'
        '    g_fn3(g_global_regions);')
replace('''    size_t guarded_pages;
    int table;
} CheckoutExtent;''', '''    size_t guarded_pages;
    int table;
    bool primed;
} CheckoutExtent;''')
anchor = 'static bool checkout_map_extent(Checkout *task, const GRegion *old, size_t slot,'
replace(anchor, Path(__file__).with_name('prepare.c').read_text() + '\n' + anchor)
replace('''    uint8_t *view = gs_os_reserve(old->usable, reserved);
    if (!view) return false;''', '''    uint8_t *view = checkout_prime_take(slot, old->usable, bytes, *file_at);
    const bool primed = view != NULL;
    if (!view) view = gs_os_reserve(old->usable, reserved);
    if (!view) return false;''')
replace('''        (CheckoutExtent){.slot = slot, .bytes = bytes, .offset = *file_at, .source = old->base};''',
        '''        (CheckoutExtent){.slot = slot, .bytes = bytes, .offset = *file_at,
                         .source = old->base, .primed = primed};''')
a = text.index('    int fd = memfd_create("goose-private-checker",')
b = text.index('    const size_t block_bytes', a)
setup = text[a:b].replace('int fd =', 'fd =').replace('uint8_t *dest =', 'dest =')
setup = setup.replace('    if (fd < 0) return false;', '    if (fd < 0) { free(copy.blocks); return false; }')
setup = setup.replace('        close(fd);\n        return false;', '        close(fd);\n        free(copy.blocks);\n        return false;')
text = text[:a] + text[b:]
replace('    CheckoutCopy copy = {.task = task, .dest = dest};', '    CheckoutCopy copy = {.task = task};')
anchor = '    pthread_t helpers[3];\n    size_t started = 0;\n    while (started < 3 && started + 1 < (size_t)jobs &&'
replace(anchor, r'''    if (getenv("GOOSE_COMPILE_PRIVATE_LAYOUT")) {
        fprintf(stderr, "LIVE_CHECKOUT_LAYOUT H %zu %zu %zu\n", task->bytes, task->extent_count, copy.count);
        for (size_t i = 0; i < task->extent_count; ++i) {
            const CheckoutExtent *e = &task->extents[i];
            fprintf(stderr, "LIVE_CHECKOUT_LAYOUT E %zu %zu %zu %zu\n",
                    e->slot, task->regions[e->slot].usable, e->bytes, e->offset);
        }
        for (size_t i = 0; i < copy.count; ++i)
            fprintf(stderr, "LIVE_CHECKOUT_LAYOUT R %zu %zu\n", copy.blocks[i].offset, copy.blocks[i].bytes);
    }
    CheckoutPrime *prime = &checkout_prime;
    bool prepared = prime->ready && prime->size == task->bytes && prime->extent_count == task->extent_count &&
                    prime->block_count == copy.count;
    for (size_t i = 0; prepared && i < copy.count; ++i)
        prepared = copy.blocks[i].offset == prime->blocks[i].offset && copy.blocks[i].bytes == prime->blocks[i].bytes;
    int fd;
    uint8_t *dest;
    if (prepared) {
        fd = prime->fd;
        dest = prime->dest;
        prime->fd = -1;
        prime->dest = NULL;
    } else {
''' + ''.join('    '+line if line.strip() else line for line in setup.splitlines(keepends=True)) + '''    }
    copy.dest = dest;
    const uint64_t began_copy = delta_ns();
''' + anchor)
replace('''    free(copy.blocks);
    SPARSE_REQUIRE(munmap(dest, task->bytes) == 0);''', '''    free(copy.blocks);
    SPARSE_REQUIRE(munmap(dest, task->bytes) == 0);
    if (getenv("GOOSE_COMPILE_PRIVATE_TIMING"))
        fprintf(stderr, "LIVE_CHECKOUT_COPY_NS %" PRIu64 "\\n", delta_ns()-began_copy);''')
replace('''    for (size_t i = 0; ok && i < task->extent_count; i++) {
        const CheckoutExtent *extent = &task->extents[i];
        if (!extent->bytes) continue;''', '''    const uint64_t began_map = delta_ns();
    size_t reused = 0;
    for (size_t i = 0; ok && i < task->extent_count; i++) {
        const CheckoutExtent *extent = &task->extents[i];
        if (prepared && extent->primed) { ++reused; continue; }
        if (!extent->bytes) continue;''')
replace('''    SPARSE_REQUIRE(close(fd) == 0);
    return ok;
}

static void checkout_dispose''', '''    SPARSE_REQUIRE(close(fd) == 0);
    if (getenv("GOOSE_COMPILE_PRIVATE_PRIME"))
        fprintf(stderr, "LIVE_CHECKOUT_PRIME_USED %d %zu %" PRIu64 "\\n",
                prepared && ok, reused, delta_ns()-began_map);
    return ok;
}

static void checkout_dispose''')
replace('''    checkout = (Checkout){.base = base, .target = fn, .check = check};
    if (!checkout_snapshot(&checkout, p, c)) {''', '''    checkout = (Checkout){.base = base, .target = fn, .check = check};
    checkout_prime_join();
    const bool ready = checkout_snapshot(&checkout, p, c);
    checkout_prime_dispose();
    if (!ready) {''')
target.write_text(text)
