#!/usr/bin/env python3
"""Save every page before the launch tracker makes a whole granule writable."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(a, b):
    global source
    if source.count(a) != 1:
        raise ValueError(f'expected one match for {a}')
    source = source.replace(a, b)


replace('''static bool reverse_write_fault(uintptr_t page, void *context) {
    const ucontext_t *machine = context;
    if (!(machine->uc_mcontext.gregs[REG_ERR] & 2)) return false;
    for (size_t t = 0; t < DELTA_TABLES; t++) {''',
        '''static void reverse_save_write_page(uintptr_t page) {
    for (size_t t = 0; t < DELTA_TABLES; t++) {''')
replace('''            table->saved[pos] = ++reverse_write_page_count;
        }
    }
    for (size_t r = 0; r < reverse_write_range_count; r++) {''',
        '''            table->saved[pos] = ++reverse_write_page_count;
        }
    }
}

static bool reverse_write_fault(uintptr_t page, void *context) {
    const ucontext_t *machine = context;
    if (!(machine->uc_mcontext.gregs[REG_ERR] & 2)) return false;
    reverse_save_write_page(page);
    for (size_t r = 0; r < reverse_write_range_count; r++) {''')
replace('''        /* Capture neighboring pages while they are still read-only. */
        memcpy(sparse_saved''',
        '''        /* The launch tracker is about to grant write access to more
           than the faulting page. Preserve each body's pre-write image. */
        if (reverse_watching)
            for (size_t j = first; j < limit; j++)
                reverse_save_write_page(table->first + j * native_page);
        /* Capture neighboring pages while they are still read-only. */
        memcpy(sparse_saved''')
args.output.write_text(source)
