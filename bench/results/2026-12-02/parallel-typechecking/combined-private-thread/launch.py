#!/usr/bin/env python3
"""Make checkout mapping isolation and pair preparation timing selectable."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace('    combined_checkout_prime();\n    pair_image_start();',
        '''    combined_checkout_prime();
    if (!getenv("GOOSE_EARLY_PAIR_DEFER_PRIME")) pair_image_start();''')
replace('''        combined_enabled = true;
        int64_t result = first_lookahead''',
        '''        combined_enabled = true;
        if (node == 9603 && getenv("GOOSE_EARLY_PAIR_DEFER_PRIME"))
            pair_image_start();
        int64_t result = first_lookahead''')
replace('''static bool first_checkout_start(int64_t base,''',
        '''/* Only the coordinator and its first worker use these regions. The
 * children don't inherit a reference to the checkout's writable tables. */
static bool first_checkout_exclude(const first_Checkout *task) {
    if (!combined_first_getenv("GOOSE_COMPILE_PRIVATE_DONTFORK")) return true;
    size_t reserved = 0;
    for (size_t i = 0; i < task->registry_count; ++i) {
        const gs_region *region = &task->registry[i];
        if (madvise(region->base, region->size, MADV_DONTFORK) != 0) return false;
        reserved += region->size;
    }
    if (madvise((void *)task->launch_bytes, task->bytes, MADV_DONTFORK) != 0) return false;
    fprintf(stderr, "LIVE_CHECKOUT_DONTFORK %zu %zu\\n",
            task->registry_count, reserved + task->bytes);
    return true;
}

static bool first_checkout_start(int64_t base,''')
replace('    const bool ready = first_checkout_snapshot(&first_checkout, p, c);',
        '''    const bool ready = first_checkout_snapshot(&first_checkout, p, c) &&
                       first_checkout_exclude(&first_checkout);''')
output.write_text(value)
