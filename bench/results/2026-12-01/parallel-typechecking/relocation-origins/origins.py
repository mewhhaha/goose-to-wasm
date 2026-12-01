#!/usr/bin/env python3
"""Trace allocation owners and the unaliased node interval at the first shift."""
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


point = "static void report_allocation_offset(int domain, int64_t before, int64_t at,"
replace(point, Path(__file__).with_name("origins.c").read_text() + "\n" + point)
point = """    const int64_t start = before + 1 > at - 512 ? before + 1 : at - 512;
    if (domain == O_NODES) {"""
replace(point, """    if (relocation_ordered && domain == O_NODES && predicted != actual)
        trace_shift_rows(before, at, predicted - actual);
""" + point)
point = """    compare_specialization_order(p, c);
    int64_t current[O_COUNT];"""
replace(point, """    compare_specialization_order(p, c);
    if (relocation_ordered) {
        trace_relocation_tree(&build_journal->intervening, 'I');
        trace_relocation_tree(&build_journal->branch, 'W');
        trace_relocation_tree(relocation_ordered, 'P');
    }
    int64_t current[O_COUNT];""")
point = """        if (charge) checkpoint_span_read(&charge_start);
        look_check(base, p, c, target, check, &work);
        if (charge) {"""
replace(point, """        begin_relocation_trace(p, c);
""" + point)
point = """        if (trim) trim_build_work((DeltaChecker *)g_address(c), floor, trim, 'P');
        fprintf(stderr, "LIVE_BUILD_ORDERED"""
replace(point, """        if (trim) trim_build_work((DeltaChecker *)g_address(c), floor, trim, 'P');
        if (relocation_ordered) finish_build_journal(p, c);
        fprintf(stderr, "LIVE_BUILD_ORDERED""")
args.output.write_text(source)
