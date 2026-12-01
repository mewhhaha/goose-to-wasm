#!/usr/bin/env python3
"""Reuse whole ordered effect and return-root lists copied by worker receipts."""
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


point = "static void record_return_receipt(int64_t, int64_t, int64_t, int64_t);"
replace(point, "static void record_summary_receipt(int, int64_t, int64_t, int64_t, int64_t);")
point = """    checker->C_function_node = function;
    for (int64_t i = effect_prefix; i < count; ++i)
        g_fn54486(base + 2, p, c, roots[i], kinds[i]);"""
replace(point, """    checker->C_function_node = function;
    const int64_t receipt_effect_start = owner_table(p, c, T_C_effects).len;
    for (int64_t i = effect_prefix; i < count; ++i)
        g_fn54486(base + 2, p, c, roots[i], kinds[i]);
    if (effect_prefix < count &&
        owner_table(p, c, T_C_effects).len == receipt_effect_start + count - effect_prefix)
        record_summary_receipt(O_EFFECTS, function, receipt_effect_start, effect_prefix, count);""")
replace(
    "        record_return_receipt(function, receipt_root_start, reusable, root_count);",
    "        record_summary_receipt(O_RETURNS, function, receipt_root_start, reusable, root_count);",
)
replace(
    """enum { RETURN_RECEIPT_LIMIT = 64 };
typedef struct { int64_t function, first, reusable, count; } ReturnReceipt;""",
    """enum { SUMMARY_RECEIPT_LIMIT = 96 };
typedef struct { int domain; int64_t function, first, reusable, count; } SummaryReceipt;""",
)
replace(
    """    size_t return_receipt_count;
    ReturnReceipt return_receipts[RETURN_RECEIPT_LIMIT];""",
    """    size_t summary_receipt_count;
    SummaryReceipt summary_receipts[SUMMARY_RECEIPT_LIMIT];""",
)
replace(
    """static void record_return_receipt(int64_t function, int64_t first, int64_t reusable, int64_t count) {
    if (!direct_build_mode || !build_peer_consumer || !build_meta ||
        build_meta->return_receipt_count >= RETURN_RECEIPT_LIMIT) return;
    build_meta->return_receipts[build_meta->return_receipt_count++] =
        (ReturnReceipt){function, first, reusable, count};
    fprintf(stderr, "LIVE_RETURN_RECEIPT %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
            function, first, reusable, count);
}""",
    """static void record_summary_receipt(int domain, int64_t function, int64_t first,
                                        int64_t reusable, int64_t count) {
    if (!direct_build_mode || !build_peer_consumer || !build_meta ||
        build_meta->summary_receipt_count >= SUMMARY_RECEIPT_LIMIT) return;
    build_meta->summary_receipts[build_meta->summary_receipt_count++] =
        (SummaryReceipt){domain, function, first, reusable, count};
    fprintf(stderr, "LIVE_%s_RECEIPT %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
            domain == O_EFFECTS ? "EFFECT" : "RETURN", function, first, reusable, count);
}""",
)
replace(Path(__file__).with_name("returns.c").read_text(),
        Path(__file__).with_name("effects.c").read_text())
replace(
    '    if (direct_build_mode && getenv("GOOSE_NATIVE_ALIAS_RETURN_RECEIPTS")) alias_return_receipts(p, c);',
    '''    if (direct_build_mode && getenv("GOOSE_NATIVE_ALIAS_RETURN_RECEIPTS"))
        alias_summary_receipts(p, c, O_RETURNS);
    if (direct_build_mode && getenv("GOOSE_NATIVE_ALIAS_EFFECT_RECEIPTS"))
        alias_summary_receipts(p, c, O_EFFECTS);''',
)
args.output.write_text(source)
