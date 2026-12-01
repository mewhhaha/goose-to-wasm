#!/usr/bin/env python3
"""Locate the durable checker tables in the frozen compiler's region plan."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
p.add_argument("output", type=Path)
a = p.parse_args()
source = a.source.read_text()
needle = """        native_start(p, c);
        stream_prepare(p);"""
insert = """        native_start(p, c);
        if (getenv("GOOSE_NATIVE_ARENA_SLOTS")) {
            for (size_t table = 0; table < DELTA_TABLES; ++table) {
                const SparseBefore *b = &sparse_before[table];
                const GArray *a = &b->array;
                if (!b->watch || !a->region || !a->region->base) continue;
                fprintf(stderr, "LIVE_ARENA_SLOT %zu %td %" PRId64 " %" PRId64 " %zu %zu\\n",
                        table, a->region - g_regions, b->watch, b->width, a->region->usable,
                        (size_t)((uintptr_t)a->region->base & ((2u << 20) - 1)));
            }
        }
        stream_prepare(p);"""
assert source.count(needle) == 1
a.output.write_text(source.replace(needle,insert))
