#!/usr/bin/env python3
"""Exclude coordinator-rebuilt indexes from the dual-worker result packets."""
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


replace(
    "static bool freeze_appends;",
    """static bool freeze_appends, publish_body_rows;

static bool coordinator_rebuilds(size_t table) {
    // These indexes are rebuilt from linked symbols and ordered specialization
    // records. The worker's private copies still serve its own ordinary checks.
    return publish_body_rows && (table == T_C_name_table ||
           table == T_C_link_scopes || table == T_C_name_hashes ||
           table == T_C_specialization_rows);
}""",
)
replace(
    """        size_t table = append_tables[index];
        const SparseBefore *before = &sparse_before[table];""",
    """        size_t table = append_tables[index];
        if (coordinator_rebuilds(table)) continue;
        const SparseBefore *before = &sparse_before[table];""",
)
replace(
    """    DeltaProgram *p = (DeltaProgram *)g_address(p_ref);
    DeltaChecker *c = (DeltaChecker *)g_address(c_ref);
    native_shared = mmap""",
    """    publish_body_rows = install_mode && getenv("GOOSE_NATIVE_BODY_PUBLICATION") &&
                        getenv("GOOSE_NATIVE_CHECKPOINT_STREAM") &&
                        getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") &&
                        !getenv("GOOSE_NATIVE_CHECKPOINT_PRELUDE_ONLY") &&
                        !getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE");
    DeltaProgram *p = (DeltaProgram *)g_address(p_ref);
    DeltaChecker *c = (DeltaChecker *)g_address(c_ref);
    native_shared = mmap""",
)
replace(
    "        if (sparse_policy[i] == SPARSE_CACHE) meta.watch = 0;",
    "        if (sparse_policy[i] == SPARSE_CACHE || coordinator_rebuilds(i)) meta.watch = 0;",
)
replace(
    """        if (policy == SPARSE_CACHE) continue;""",
    """        if (coordinator_rebuilds(i)) {
            // No consumer can decode omitted bytes as this table's rows.
            diff->worker_len = before->array.len;
            continue;
        }
        if (policy == SPARSE_CACHE) continue;""",
)
replace(
    """    fprintf(stderr,"NATIVE_PACKET %zu %zu %zu %zu %""" ,
    """    if (publish_body_rows) fputs("LIVE_BODY_PUBLICATION\\n", stderr);
    fprintf(stderr,"NATIVE_PACKET %zu %zu %zu %zu %""",
)
args.output.write_text(source)
