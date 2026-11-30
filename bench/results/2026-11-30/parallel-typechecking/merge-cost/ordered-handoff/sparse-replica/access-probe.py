#!/usr/bin/env python3
"""Diagnose which inherited checker pages the completing worker actually touches."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('static void sparse_fault(int signal_number, siginfo_t *info, void *context) {', '''#include <ucontext.h>

static bool worker_access_probe;
static uint8_t *worker_access[DELTA_TABLES];

static void report_worker_access(void) {
    if (!worker_access_probe) return;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        const SparseBefore *b = &sparse_before[table];
        if (!worker_access[table]) continue;
        size_t count = (b->limit - b->first) / native_page;
        size_t first = 0;
        while (first < count) {
            uint8_t kind = worker_access[table][first];
            size_t end = first + 1;
            while (end < count && worker_access[table][end] == kind) ++end;
            if (kind) fprintf(stderr, "LIVE_WORKER_ACCESS %zu %zu %zu %u\\n", table, first, end, kind);
            first = end;
        }
        fprintf(stderr, "LIVE_WORKER_ACCESS_TABLE %zu %zu\\n", table, count);
    }
}

static void sparse_fault(int signal_number, siginfo_t *info, void *context) {''')
replace('''        size_t index = (page - table->first) / native_page;
        if (table->pages[index] || sparse_dirty >= SPARSE_DIRTY) _exit(79);''', '''        size_t index = (page - table->first) / native_page;
        if (worker_access_probe) {
            const ucontext_t *machine = context;
            bool write = (machine->uc_mcontext.gregs[REG_ERR] & 2) != 0;
            if (!write) {
                worker_access[i][index] |= 1;
                if (mprotect((void *)page, native_page, PROT_READ) != 0) _exit(80);
                return;
            }
            worker_access[i][index] |= 2;
            if (mprotect((void *)page, native_page, PROT_READ) != 0) _exit(80);
        }
        if (table->pages[index] || sparse_dirty >= SPARSE_DIRTY) _exit(79);''')
replace('''    shared_appends_track();
    sparse_saved = mmap''', '''    shared_appends_track();
    worker_access_probe = getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE") != NULL;
    if (worker_access_probe) native_granule = 1;
    sparse_saved = mmap''')
replace('''        t->pages = calloc((t->limit - t->first) / native_page, sizeof *t->pages);
        SPARSE_REQUIRE(t->pages && mprotect((void *)t->first, t->limit - t->first, PROT_READ) == 0);''', '''        size_t count = (t->limit - t->first) / native_page;
        t->pages = calloc(count, sizeof *t->pages);
        if (worker_access_probe) {
            worker_access[i] = calloc(count, 1);
            SPARSE_REQUIRE(worker_access[i]);
        }
        int access = worker_access_probe ? PROT_NONE : PROT_READ;
        SPARSE_REQUIRE(t->pages && mprotect((void *)t->first, t->limit - t->first, access) == 0);''')
replace('''    look_check(base, p, c, stream_target, check, look_state.result);
    native_finish(p, c);
    native_owner_finish(p, c, WORKER);
    _exit(0);''', '''    look_check(base, p, c, stream_target, check, look_state.result);
    native_finish(p, c);
    native_owner_finish(p, c, WORKER);
    report_worker_access();
    _exit(0);''')
args.output.write_text(source)
