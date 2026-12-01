#!/usr/bin/env python3
"""Preserve launch guards when resetting tracking for the continuing body."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace('    if (continue_incremental || getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE"))',
        '    if (getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE"))')
replace("    SPARSE_REQUIRE(!dual_snapshot && !worker_access_probe && !append_table_count);",
        "    SPARSE_REQUIRE(!worker_access_probe && !append_table_count);")
needle = """    snapshot_sparse_tables(p, c);
    native_track();
}

static void continue_worker"""
replace(needle, """    snapshot_sparse_tables(p, c);
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        const SparseReplica *r = &worker_replica[i];
        const SparseBefore *table = &sparse_before[i];
        if (r->hidden && table->watch)
            SPARSE_REQUIRE((uintptr_t)table->array.data == r->original);
    }
    native_track();
    if (dual_snapshot) {
        replica_early_guard = false;
        protect_worker_holes();
    }
}

static void continue_worker""")
args.output.write_text(source)
