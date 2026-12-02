#!/usr/bin/env python3
"""Trace the first false-cycle diagnostics in an early checker worker."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace('static int64_t cycle_token = -2;',
        'static int64_t cycle_token = -2;\nstatic int64_t launch_checking_depth;')
replace('    if (cycle_token < 0 || fn < 0) return;',
        '''    const bool early_cycle_probe = getenv("GOOSE_EARLY_CYCLE_PROBE") != NULL;
    if (fn < 0 || (early_cycle_probe ? !backedge || !delta_child : cycle_token < 0)) return;''')
replace('    if (entry.token != cycle_token) return;',
        '''    if (early_cycle_probe ? (entry.flags & 16) != 0 : entry.token != cycle_token) return;''')
replace('    const char *profile = getenv("GOOSE_NATIVE_CHECKPOINT_SPAN");',
        '''    launch_checking_depth = ((const DeltaChecker *)g_address(c))->C_checking_count;
        const char *profile = getenv("GOOSE_NATIVE_CHECKPOINT_SPAN");''')
replace('    int next = snprintf(log + written, sizeof log - (size_t)written, "CYCLE_STACK %c", cycle_role());',
        '''    int next = snprintf(log + written, sizeof log - (size_t)written,
                        "CYCLE_STACK %c inherited=%" PRId64, cycle_role(), launch_checking_depth);''')
output.write_text(value)
