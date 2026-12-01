#!/usr/bin/env python3
"""Track the continuing receipt from the worker state after complete."""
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


start = source.index("static void native_start(GRef p_ref, GRef c_ref) {")
end = source.index("#include <ucontext.h>", start)
native_start = source[start:end]
first = native_start.index("    for (size_t i = 0; i < DELTA_TABLES; i++) {")
last = native_start.index("\n}", first)
snapshot = native_start[first:last]
assert "sparse_before[i] = meta;" in snapshot
new = """static void snapshot_sparse_tables(DeltaProgram *p, DeltaChecker *c) {
""" + snapshot + """
}

""" + native_start[:first] + "    snapshot_sparse_tables(p, c);" + native_start[last:]
replace(native_start, new)

needle = """                   stream_target == 1037136 && install_mode == 2 && !prepare_root_mode &&
                   !getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE"));"""
replace(needle, """                   stream_target == 1037136 && install_mode == 2 && !prepare_root_mode);
    continue_incremental = getenv("GOOSE_NATIVE_CONTINUED_DELTA") != NULL;
    if (continue_incremental || getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE"))
        SPARSE_REQUIRE(!getenv("GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN"));
    if (continue_incremental)
        SPARSE_REQUIRE(!getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE"));""")
needle = """static pid_t continued_pid;"""
replace(needle, needle + "\nstatic bool continue_incremental;")

needle = """static void continue_worker(int64_t base, GRef p, GRef c, LeaseCheck check) {"""
replace(needle, """static void continue_reset_tracking(GRef p_ref, GRef c_ref) {
    SPARSE_REQUIRE(!dual_snapshot && !worker_access_probe && !append_table_count);
    for (size_t i = 0; i < DELTA_TABLES; ++i) {
        SparseBefore *table = &sparse_before[i];
        if (table->first < table->limit)
            SPARSE_REQUIRE(mprotect((void *)table->first, table->limit - table->first,
                                   PROT_READ | PROT_WRITE) == 0);
        free(table->pages);
        free(table->mirror);
    }
    SPARSE_REQUIRE(sigaction(SIGSEGV, &sparse_previous, NULL) == 0 &&
                   munmap(sparse_saved, SPARSE_DIRTY * native_page) == 0);
    sparse_dirty = 0;
    sparse_faults = 0;
    DeltaProgram *p = (DeltaProgram *)g_address(p_ref);
    DeltaChecker *c = (DeltaChecker *)g_address(c_ref);
    memcpy(&sparse_p, p, sizeof sparse_p);
    memcpy(&sparse_c, c, sizeof sparse_c);
    snapshot_sparse_tables(p, c);
    native_track();
}

""" + needle)
begin = source.index("    next->count = previous->count;", source.index(needle))
end = source.index("    int32_t first = next->count;", begin)
old = source[begin:end]
assign = "    continued_check->earlier_bodies = continued_body_count(previous, 0);\n"
assert old.endswith(assign)
block = "".join("    " + line for line in old.removesuffix(assign).splitlines(keepends=True))
replace(old, """    if (continue_incremental) {
        owner_lengths(p, c, continued_owners->base);
    } else {
""" + block + """    }
""" + assign)
needle = """    stream_stage = 2;

    // Keep the launch preimages and the private checker from complete.
    // The continuing packet is cumulative and has its own backing."""
replace(needle, """    stream_stage = 2;
    if (continue_incremental) continue_reset_tracking(p, c);

    // Keep the private checker from complete and a separate receipt backing.""")
needle = """    continued_check->bodies = continued_body_count(next, first);
    native_finish(p, c);
    finish_worker_owners(p, c);"""
replace(needle, needle + "\n    report_worker_access();")
args.output.write_text(source)
