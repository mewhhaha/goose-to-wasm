#!/usr/bin/env python3
"""Share worker append pages and retire detached regions off the ordered join."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('''    native_shared->protection_start = native_shared->work_start = delta_ns();
    sigjmp_buf failed;''',
        '''    native_shared->protection_start = delta_ns();
    sigjmp_buf failed;''')
replace('''        running_checkout = task;
        look_check(task->base''',
        '''        running_checkout = task;
        shared_appends_track();
        native_shared->work_start = delta_ns();
        look_check(task->base''')
replace('''static int checkout_join(void) {
    if (!checkout.started) return 0;
    SPARSE_REQUIRE(pthread_join(checkout.thread, NULL) == 0);
    int status = checkout.result;
    checkout_dispose(&checkout);
    fprintf(stderr, "LIVE_CHECKOUT_JOIN %d\\n", status);
    return status;
}''', '''static void *checkout_reclaim(void *opaque) {
    Checkout *task = opaque;
    uint64_t start = delta_ns();
    checkout_dispose(task);
    free(task);
    fprintf(stderr, "LIVE_CHECKOUT_RECLAIM %" PRIu64 "\\n", delta_ns() - start);
    return NULL;
}

static int checkout_join(void) {
    if (!checkout.started) return 0;
    SPARSE_REQUIRE(pthread_join(checkout.thread, NULL) == 0);
    int status = checkout.result;
    if (getenv("GOOSE_COMPILE_PRIVATE_RECLAIM")) {
        Checkout *released = malloc(sizeof *released);
        if (released) {
            *released = checkout;
            pthread_t cleaner;
            if (pthread_create(&cleaner, NULL, checkout_reclaim, released) == 0) {
                SPARSE_REQUIRE(pthread_detach(cleaner) == 0);
                memset(&checkout, 0, sizeof checkout);
                fprintf(stderr, "LIVE_CHECKOUT_JOIN %d\\n", status);
                return status;
            }
            free(released);
        }
    }
    checkout_dispose(&checkout);
    fprintf(stderr, "LIVE_CHECKOUT_JOIN %d\\n", status);
    return status;
}''')
replace('''            SPARSE_REQUIRE(owned && native_shared && !append_table_count && !peer_exchange &&''',
        '''            SPARSE_REQUIRE(owned && native_shared && !freeze_appends && !peer_exchange &&''')
args.output.write_text(source)
