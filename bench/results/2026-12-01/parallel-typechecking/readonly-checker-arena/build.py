#!/usr/bin/env python3
"""Keep the coordinator's already populated pages mapped during worker checking."""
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


replace('''static void checkout_guard_fault(uintptr_t address);
static void gs_fault_handler''', '''static void checkout_guard_fault(uintptr_t address);
static int arena_readonly_fault(uintptr_t address, int code);
static void gs_fault_handler''')
replace('''    checkout_guard_fault((uintptr_t)hit);
    for (long i''', '''    checkout_guard_fault((uintptr_t)hit);
    if (sig == SIGSEGV && arena_readonly_fault((uintptr_t)hit, info->si_code)) return;
    for (long i''')
replace('''static ArenaPlan arena_plan[] = {
''', '''static ArenaPlan arena_plan[] = {
    {.table = 0, .slot = 48},   /* Program.text */
    {.table = 3, .slot = 51},   /* Program.tokens */
''')
replace('''static bool arena_frozen;
''', '''static bool arena_frozen;
static bool readonly_arenas;
static GS_TLS volatile sig_atomic_t readonly_arena_active;
static GS_TLS volatile sig_atomic_t readonly_arena_detaches;
''')
replace('''    arena_owner = g_regions;
    if (atexit(arena_dispose))''', '''    readonly_arenas = getenv("GOOSE_COMPILE_READONLY_ARENAS") != NULL;
    arena_owner = g_regions;
    if (atexit(arena_dispose))''')
replace('''        const uintptr_t base = (uintptr_t)region->base;
        for (size_t at = 0; at < table->pages;) {''', '''        const uintptr_t base = (uintptr_t)region->base;
        if (readonly_arenas) {
            size_t first = 0;
            while (first < table->pages) {
                while (first < table->pages && !table->written[first]) first++;
                size_t end = first;
                while (end < table->pages && table->written[end]) end++;
                if (end > first && !arena_map_extent(region, region->base + first * page,
                                                     (end - first) * page)) return;
                first = end;
            }
            continue;
        }
        for (size_t at = 0; at < table->pages;) {''')
replace('''static void arena_make_private(void) {''', r'''
static int arena_readonly_fault(uintptr_t address, int code) {
    if (!readonly_arena_active || code != SEGV_ACCERR) return false;
    for (size_t i = 0; i < arena_extent_count; i++) {
        const ArenaExtent *e = &arena_extents[i];
        const uintptr_t begin = (uintptr_t)e->address;
        if (address < begin || address - begin >= e->bytes) continue;
        const uintptr_t page = address & ~(native_page - 1);
        const off_t offset = e->offset + (off_t)(page - begin);
        // Detach precisely the coordinator page that changed. The worker
        // and its baseline still map the original file page.
        void *mapping = (void *)syscall(SYS_mmap, (void *)page, native_page,
                                      PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_FIXED,
                                      arena_fd, offset);
        if (mapping != (void *)page) _exit(88);
        readonly_arena_detaches++;
        return true;
    }
    return false;
}

static bool arena_readonly_begin(void) {
    if (!readonly_arenas || arena_fd < 0 || !arena_extent_count || arena_frozen)
        return false;
    const uint64_t start = delta_ns();
    // These pages stay read-only in the coordinator while the worker runs.
    // Its mappings are private. The seal forbids a new writable shared map.
    if (fcntl(arena_fd, F_ADD_SEALS, F_SEAL_FUTURE_WRITE | F_SEAL_GROW | F_SEAL_SHRINK))
        return false;
    size_t i = 0, size = 0;
    for (; i < arena_extent_count; i++) {
        const ArenaExtent *e = &arena_extents[i];
        if (mprotect(e->address, e->bytes, PROT_READ)) break;
        size += e->bytes;
    }
    if (i != arena_extent_count) {
        for (size_t j = 0; j < i; j++)
            SPARSE_REQUIRE(mprotect(arena_extents[j].address, arena_extents[j].bytes,
                                    PROT_READ | PROT_WRITE) == 0);
        return false;
    }
    readonly_arena_detaches = 0;
    readonly_arena_active = true;
    arena_frozen = true;
    fprintf(stderr, "LIVE_ARENA_READONLY %zu %zu %" PRIu64 "\n", i, size, delta_ns() - start);
    return true;
}

static void arena_readonly_end(bool abandon) {
    if (!readonly_arena_active) return;
    readonly_arena_active = false;
    for (size_t i = 0; i < arena_extent_count; i++) {
        const ArenaExtent *e = &arena_extents[i];
        if (abandon) {
            // Launch failed. Leave the ranges private for the usual fork path.
            SPARSE_REQUIRE(mmap(e->address, e->bytes, PROT_READ | PROT_WRITE,
                                MAP_PRIVATE | MAP_FIXED, arena_fd, e->offset) == e->address);
        } else {
            SPARSE_REQUIRE(mprotect(e->address, e->bytes, PROT_READ | PROT_WRITE) == 0);
        }
    }
    fprintf(stderr, "LIVE_ARENA_DETACH %d\n", (int)readonly_arena_detaches);
}

static void arena_make_private(void) {''')
replace('''    int status = checkout.result;
    if (getenv("GOOSE_COMPILE_PRIVATE_RECLAIM"))''', '''    int status = checkout.result;
    arena_readonly_end(false);
    if (getenv("GOOSE_COMPILE_PRIVATE_RECLAIM"))''')
replace('''            arena_make_private();
            checkout_mode = checkout_start(base, p, c, look_state.callee, check);''', '''            if (!arena_readonly_begin()) arena_make_private();
            checkout_mode = checkout_start(base, p, c, look_state.callee, check);
            if (!checkout_mode) arena_readonly_end(true);''')
replace('''            if (checkout_mode) {
                owned_side = PREDECESSOR;''', '''            if (checkout_mode) {
                if (readonly_arena_active && getenv("GOOSE_COMPILE_READONLY_WRITE_TEST")) {
                    volatile uint8_t *test = arena_extents[0].address;
                    *test = *test;
                }
                owned_side = PREDECESSOR;''')
args.output.write_text(source)
