#!/usr/bin/env python3
"""Identify speculative backedges into the complete worker's inherited stack."""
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
    """static int64_t cycle_token = -2;""",
    """static int64_t cycle_token = -2;
static int64_t build_inherited_depth = -1;""",
)
replace(
    """static void cycle_check(GRef p, GRef c, int64_t fn, int backedge) {
    if (cycle_token == -2) {""",
    """static void cycle_check(GRef p, GRef c, int64_t fn, int backedge) {
    if (backedge && build_inherited_depth >= 0) {
        const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
        OwnerRows active = owner_table(p, c, T_C_checking);
        const g_t17 target = look_node((DeltaProgram *)g_address(p), fn);
        int64_t index = 0;
        while (index < checker->C_checking_count &&
               cell64(owner_row(active, index, active.width), 0) != fn)
            ++index;
        fprintf(stderr, "LIVE_BUILD_BACKEDGE %" PRId64 " %" PRId32 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId32 "\\n",
                fn, target.f3, index, build_inherited_depth, checker->C_checking_count,
                target.f1, target.f8);
    }
    if (cycle_token == -2) {""",
)
replace(
    """    const g_t17 target = look_node((DeltaProgram *)g_address(p), BUILD_ORDERED_BODY);""",
    """    if (getenv("GOOSE_BUILD_TRACE_CYCLES")) {
        const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
        build_inherited_depth = checker->C_checking_count;
    }
    const g_t17 target = look_node((DeltaProgram *)g_address(p), BUILD_ORDERED_BODY);""",
)
args.output.write_text(source)
