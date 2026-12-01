#!/usr/bin/env python3
"""Track first touches of the private worker's inherited pages by phase."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('static void checkout_guard_fault(uintptr_t address);',
        'static int checkout_guard_fault(uintptr_t address);')
replace('    checkout_guard_fault((uintptr_t)hit);',
        '    if (checkout_guard_fault((uintptr_t)hit)) return;')
replace('    uint8_t *keep;\n    size_t guarded_pages;\n    int table;\n    bool primed;',
        '    uint8_t *keep, *access;\n    size_t guarded_pages;\n    int table;\n    bool primed;')
start = text.index('static void checkout_guard_fault(uintptr_t address) {')
end = text.index('static void checkout_reject(int code)', start)
text = text[:start] + r'''static GS_TLS volatile sig_atomic_t checkout_phase;

static int checkout_guard_fault(uintptr_t address) {
    Checkout *task = running_checkout;
    if (!task || !checkout_failure) return false;
    for (size_t i = 0; i < task->extent_count; i++) {
        CheckoutExtent *extent = &task->extents[i];
        if (!extent->keep && !extent->access) continue;
        uintptr_t base = (uintptr_t)task->regions[extent->slot].base;
        if (address < base || address - base >= extent->bytes) continue;
        const size_t page = (address - base) / native_page;
        if (page < extent->guarded_pages && !extent->keep[page]) {
            report_sparse_hole((size_t)extent->table, page);
            siglongjmp(*checkout_failure, 96);
        }
        if (!extent->access || extent->access[page]) return false;
        extent->access[page] = (uint8_t)checkout_phase;
        if (mprotect((void *)(base + page * native_page), native_page,
                     PROT_READ | PROT_WRITE) != 0)
            siglongjmp(*checkout_failure, 97);
        return true;
    }
    return false;
}

static void checkout_track_access(Checkout *task) {
    checkout_phase = 1;
    for (size_t i = 0; i < task->extent_count; i++) {
        CheckoutExtent *extent = &task->extents[i];
        size_t pages = extent->bytes / native_page;
        if (!pages) continue;
        extent->access = calloc(pages, 1);
        SPARSE_REQUIRE(extent->access);
        SPARSE_REQUIRE(mprotect(task->regions[extent->slot].base, extent->bytes, PROT_NONE) == 0);
    }
}

static void checkout_report_access(const Checkout *task) {
    fprintf(stderr, "LIVE_CHECKOUT_ACCESS_PAGE %zu\n", native_page);
    for (size_t i = 0; i < task->extent_count; i++) {
        const CheckoutExtent *extent = &task->extents[i];
        if (!extent->access) continue;
        const size_t pages = extent->bytes / native_page;
        fprintf(stderr, "LIVE_CHECKOUT_ACCESS_EXTENT %zu %d %zu\n",
                extent->slot, extent->keep ? extent->table : -1, pages);
        for (size_t first = 0; first < pages;) {
            const unsigned phase = extent->access[first];
            size_t end = first + 1;
            while (end < pages && extent->access[end] == phase) ++end;
            if (phase)
                fprintf(stderr, "LIVE_CHECKOUT_ACCESS_RUN %zu %zu %zu %u\n",
                        extent->slot, first, end, phase);
            first = end;
        }
    }
}

''' + text[end:]
replace('    for (size_t i = 0; i < task->extent_count; i++) free(task->extents[i].keep);',
        '    for (size_t i = 0; i < task->extent_count; i++) {\n'
        '        free(task->extents[i].keep);\n'
        '        free(task->extents[i].access);\n'
        '    }')
replace('    set_owner_cursors(p, c);\n    sparse_thread_before = &task->tables;',
        '    sparse_thread_before = &task->tables;')
replace('''        running_checkout = task;
        shared_appends_track();
        native_shared->work_start = delta_ns();
        look_check(task->base, p, c, task->target, task->check, look_state.result);
        native_finish(p, c);
        checkout_packet_headers(task);
        finish_worker_owners(p, c);
''', '''        running_checkout = task;
        const bool probe = getenv("GOOSE_COMPILE_PRIVATE_ACCESS") != NULL;
        if (probe) checkout_track_access(task);
        set_owner_cursors(p, c);
        shared_appends_track();
        checkout_phase = 2;
        native_shared->work_start = delta_ns();
        look_check(task->base, p, c, task->target, task->check, look_state.result);
        checkout_phase = 3;
        native_finish(p, c);
        checkout_packet_headers(task);
        finish_worker_owners(p, c);
        if (probe) checkout_report_access(task);
''')
target.write_text(text)
