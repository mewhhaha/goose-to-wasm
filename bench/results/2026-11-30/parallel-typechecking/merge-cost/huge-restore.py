#!/usr/bin/env python3
"""Restore dense read-mostly compiler arenas before lifetime analysis."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static int64_t lookahead(int64_t base,', '''static void restore_dense_pages(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_LIFETIME_HUGE")) return;
    const size_t huge_bytes = 2u << 20;
    const int tables[] = {T_P_nodes, T_P_types, T_P_symbols};
    uint64_t start = delta_ns();
    size_t success = 0, rejected = 0;
    for (size_t t = 0; t < sizeof tables / sizeof *tables; ++t) {
        GArray a = sparse_array((DeltaProgram *)g_address(p), (DeltaChecker *)g_address(c), tables[t]);
        if (!a.len || a.data != a.region->base || a.data != a.region->entry) continue;
        uintptr_t base = (uintptr_t)a.data;
        // The runtime excludes the first 2 MiB from transparent huge pages.
        uintptr_t first = (base + 2 * huge_bytes - 1) & ~(uintptr_t)(huge_bytes - 1);
        uintptr_t last = (base + (size_t)a.len * (size_t)a.region->width) & ~(uintptr_t)(huge_bytes - 1);
        for (uintptr_t at = first; at < last; at += huge_bytes) {
            if (madvise((void *)at, huge_bytes, MADV_COLLAPSE) == 0) ++success;
            else ++rejected;
        }
    }
    fprintf(stderr, "LIVE_HUGE_RESTORE %zu %zu %" PRIu64 "\\n",
            success, rejected, delta_ns() - start);
}

static int64_t lookahead(int64_t base,''')
replace('''            fprintf(stderr, "LIVE_STATE_INSTALLED\\n");
            report_data_pages("parallel-after", p, c);''', '''            fprintf(stderr, "LIVE_STATE_INSTALLED\\n");
            if (prelude_only && stream_stage == 1) restore_dense_pages(p, c);
            report_data_pages("parallel-after", p, c);''')
args.output.write_text(s)
