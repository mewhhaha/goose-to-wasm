#!/usr/bin/env python3
"""Record the first syntax write in each backed-up node granule."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


anchor = 'static void first_sparse_fault(int signal_number, siginfo_t *info, void *context) {'
replace(anchor, '''static struct { uintptr_t instruction, node_offset; } dense_faults[32768];
static volatile sig_atomic_t dense_fault_count;
_Static_assert(__atomic_always_lock_free(sizeof(uintptr_t), 0), "fault trace stores");

''' + anchor)
anchor = '        memcpy(first_sparse_saved + (size_t)first_sparse_dirty * first_native_page,(void *)address,bytes);'
replace(anchor, '''        if (i == T_P_nodes) {
            sig_atomic_t n = dense_fault_count;
            if ((size_t)n == sizeof dense_faults / sizeof *dense_faults) _exit(96);
            const ucontext_t *machine = context;
            __atomic_store_n(&dense_faults[n].instruction, (uintptr_t)machine->uc_mcontext.gregs[REG_RIP],
                             __ATOMIC_RELAXED);
            __atomic_store_n(&dense_faults[n].node_offset, (uintptr_t)info->si_addr - table->first,
                             __ATOMIC_RELAXED);
            dense_fault_count = n + 1;
        }
''' + anchor)
anchor = '    if (dense && !strcmp(layout, "materialize")) first_dense_materialize();'
replace(anchor, '''    if (dense) {
        for (sig_atomic_t i = 0; i < dense_fault_count; ++i)
            fprintf(stderr, "LIVE_DENSE_SYNTAX_FAULT %" PRIxPTR " %" PRIuPTR "\\n",
                    __atomic_load_n(&dense_faults[i].instruction, __ATOMIC_RELAXED),
                    __atomic_load_n(&dense_faults[i].node_offset, __ATOMIC_RELAXED));
    }
''' + anchor)
target.write_text(value)
