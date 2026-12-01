#!/usr/bin/env python3
"""Try huge-page staging and reuse the compiler's native pool for launch copies."""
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


replace('''static bool checkout_file(Checkout *task, int jobs) {''', r'''
static void checkout_copy_pool(int64_t base, const void *packet, int64_t begin, int64_t end) {
    (void)base; (void)begin; (void)end;
    checkout_copy_blocks((void *)packet);
}

static uint8_t *checkout_huge_destination(int fd, size_t bytes) {
    const size_t huge = 2 * 1024 * 1024;
    uint8_t *reservation = mmap(NULL, bytes + huge, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (reservation == MAP_FAILED) return MAP_FAILED;
    uintptr_t begin = (uintptr_t)reservation;
    size_t prefix = ((begin + huge - 1) & ~(huge - 1)) - begin;
    uint8_t *aligned = reservation + prefix;
    uint8_t *mapping = mmap(aligned, bytes, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_FIXED, fd, 0);
    if (mapping == MAP_FAILED) {
        SPARSE_REQUIRE(munmap(reservation, bytes + huge) == 0);
        return MAP_FAILED;
    }
    if (prefix) SPARSE_REQUIRE(munmap(reservation, prefix) == 0);
    SPARSE_REQUIRE(munmap(aligned + bytes, huge - prefix) == 0);
    return mapping;
}

static bool checkout_file(Checkout *task, int jobs) {''')
replace('''    uint8_t *dest = mmap(NULL, task->bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (dest == MAP_FAILED)''', '''    bool huge = getenv("GOOSE_COMPILE_PRIVATE_HUGEPAGE") != NULL;
    uint8_t *dest = huge ? checkout_huge_destination(fd, task->bytes) : MAP_FAILED;
    huge = dest != MAP_FAILED && madvise(dest, task->bytes, MADV_HUGEPAGE) == 0;
    if (dest == MAP_FAILED)
        dest = mmap(NULL, task->bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (dest == MAP_FAILED)''')
replace('''    pthread_t helpers[3];
    size_t started = 0;
    while (started < 3 && started + 1 < (size_t)jobs &&
           pthread_create(&helpers[started], NULL, checkout_copy_blocks, &copy) == 0)
        started++;
    checkout_copy_blocks(&copy);
    for (size_t i = 0; i < started; i++) SPARSE_REQUIRE(pthread_join(helpers[i], NULL) == 0);''', '''    const bool used_pool = getenv("GOOSE_COMPILE_PRIVATE_KEEP_POOL") &&
                           g_cpool_run_spmd(jobs, 4, 0, checkout_copy_pool, &copy);
    if (!used_pool) {
        pthread_t helpers[3];
        size_t started = 0;
        while (started < 3 && started + 1 < (size_t)jobs &&
               pthread_create(&helpers[started], NULL, checkout_copy_blocks, &copy) == 0)
            started++;
        checkout_copy_blocks(&copy);
        for (size_t i = 0; i < started; i++) SPARSE_REQUIRE(pthread_join(helpers[i], NULL) == 0);
    }
    if (used_pool || huge)
        fprintf(stderr, "LIVE_CHECKOUT_COPY_RUNTIME %d %d\\n", used_pool, huge);''')
replace('''        g_cpool_shutdown();
        prefix_part("pool_shutdown");
        if (compile_predecessor && getenv("GOOSE_COMPILE_PRIVATE_CHECKER")) {''', '''        const bool threaded = compile_predecessor && getenv("GOOSE_COMPILE_PRIVATE_CHECKER");
        const bool keep_pool = threaded && getenv("GOOSE_COMPILE_PRIVATE_KEEP_POOL");
        if (!keep_pool) g_cpool_shutdown();
        prefix_part("pool_shutdown");
        if (threaded) {''')
replace('''        }
        dual_access_probe = (compile_predecessor || (independent_complete && !prelude_only))''', '''        }
        if (keep_pool) g_cpool_shutdown();
        dual_access_probe = (compile_predecessor || (independent_complete && !prelude_only))''')
args.output.write_text(source)
