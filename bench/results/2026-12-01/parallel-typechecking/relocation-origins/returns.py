#!/usr/bin/env python3
"""Alias return roots copied from a receipt to the coordinator's proven list."""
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


point = "static g_t1 read_emitter(int64_t base, GRef p, GRef c, int64_t function, int64_t route) {"
replace(point, """static void record_return_receipt(int64_t, int64_t, int64_t, int64_t);
""" + point)
point = """    checker->C_function_node = caller;
    for (int64_t i = reusable; i < root_count; ++i)
        g_fn103193(base + 2, c, returned[i]);"""
replace(point, """    checker->C_function_node = caller;
    const int64_t receipt_root_start = owner_table(p, c, T_C_return_roots).len;
    for (int64_t i = reusable; i < root_count; ++i)
        g_fn103193(base + 2, c, returned[i]);
    if (reusable < root_count &&
        owner_table(p, c, T_C_return_roots).len == receipt_root_start + root_count - reusable)
        record_return_receipt(function, receipt_root_start, reusable, root_count);
""")
point = """/* Export the descendant's body packet, retaining complete-worker ID translation. */
typedef struct {"""
replace(point, """enum { RETURN_RECEIPT_LIMIT = 64 };
typedef struct { int64_t function, first, reusable, count; } ReturnReceipt;

""" + point)
point = """    uint64_t table_offset[DELTA_TABLES];
} BuildPacketMeta;"""
replace(point, """    uint64_t table_offset[DELTA_TABLES];
    size_t return_receipt_count;
    ReturnReceipt return_receipts[RETURN_RECEIPT_LIMIT];
} BuildPacketMeta;""")
point = "static BuildPacketMeta *build_meta;"
replace(point, point + """

static void record_return_receipt(int64_t function, int64_t first, int64_t reusable, int64_t count) {
    if (!direct_build_mode || !build_peer_consumer || !build_meta ||
        build_meta->return_receipt_count >= RETURN_RECEIPT_LIMIT) return;
    build_meta->return_receipts[build_meta->return_receipt_count++] =
        (ReturnReceipt){function, first, reusable, count};
    fprintf(stderr, "LIVE_RETURN_RECEIPT %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
            function, first, reusable, count);
}""")
point = "static bool plan_build_ids(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("returns.c").read_text() + "\n" + point)
point = """    if (getenv("GOOSE_NATIVE_ALLOC_INTERN_ROWS")) refine_type_symbol_rows(p, c);
    if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_TEXT")) pair_build_text(p, c);"""
replace(point, """    if (getenv("GOOSE_NATIVE_ALLOC_INTERN_ROWS")) refine_type_symbol_rows(p, c);
    if (direct_build_mode && getenv("GOOSE_NATIVE_ALIAS_RETURN_RECEIPTS")) alias_return_receipts(p, c);
    if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_TEXT")) pair_build_text(p, c);""")
args.output.write_text(source)
