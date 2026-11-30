#!/usr/bin/env python3
"""Take the child's writable copy of hot tables before its speculative check."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {', '''static bool worker_pages_enabled;

// Populate only complete inherited windows. The worker takes the private
// writable copies before installing the page-change tracker.
static void prepare_worker_pages(void) {
    enum { huge = 2 * 1024 * 1024 };
    const int tables[] = {T_P_nodes, T_P_types, T_P_symbols};
    uint64_t start = delta_ns();
    size_t windows = 0, rejected = 0;
    for (size_t n = 0; n < sizeof tables / sizeof *tables; ++n) {
        const SparseBefore *meta = &sparse_before[tables[n]];
        uintptr_t base = (uintptr_t)meta->array.data;
        if (!base || meta->watch <= 0 || meta->width <= 0 ||
            meta->array.region->base != meta->array.data || base % huge)
            continue;
        uintptr_t end = (base + (size_t)meta->watch * (size_t)meta->width) & ~(uintptr_t)(huge - 1);
        uintptr_t first = base + huge;
        if (first >= end) continue;
        size_t count = (end - first) / huge;
        if (madvise((void *)first, end - first, MADV_POPULATE_WRITE) == 0) windows += count;
        else rejected += count;
    }
    fprintf(stderr, "LIVE_WORKER_PAGES %zu %zu %" PRIu64 "\\n",
            windows, rejected, delta_ns() - start);
}

static void start_complete_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {''')
replace('''    if (root_input) SPARSE_REQUIRE(close(root_signal[1]) == 0);
    native_owner_stage(WORKER);
    native_track();''', '''    if (root_input) SPARSE_REQUIRE(close(root_signal[1]) == 0);
    native_owner_stage(WORKER);
    if (worker_pages_enabled) prepare_worker_pages();
    native_track();''')
replace('''        stream_prepare(p);
        if (early_frontend) record_early_shape''', '''        stream_prepare(p);
        worker_pages_enabled = !early_frontend && ordered_prelude_count &&
                               getenv("GOOSE_NATIVE_WORKER_PAGES");
        if (early_frontend) record_early_shape''')
replace('if (prelude_only && !early_frontend) {',
        'if (prelude_only && !early_frontend && !worker_pages_enabled) {')
replace('if (prelude_only && stream_stage == 1 && !early_frontend) restore_dense_pages(p, c);',
        'if (prelude_only && stream_stage == 1 && !early_frontend && !worker_pages_enabled) restore_dense_pages(p, c);')
args.output.write_text(s)
