#!/usr/bin/env python3
"""Trace earlier root consumers and replay their original snapshot on entry."""
import argparse
import gzip
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("prefix_log", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


with gzip.open(args.prefix_log, "rt") as trace:
    old_nodes = sorted({int(row[2]) for line in trace
                        if line.startswith("LIVE_PREP_ROOT_COHORT 34 ")
                        for row in [line.split()]
                        if row[2] == row[3] and int(row[2]) < 1000000})
assert len(old_nodes) == 174

needle = "static bool prepare_root_watching;"
replace(needle, "static const int32_t old_root_nodes[] = {" +
        ", ".join(map(str, old_nodes)) + "};\n" +
        Path(__file__).with_name("body-scope.c").read_text() + "\n" + needle)
needle = """        if (value < 1250000 || head < 0) return;"""
replace(needle, """        if (prepare_old_root_node(value)) {
            const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
            prepare_root_record(c, "old_write", checker->C_function_node, value, head);
            return;
        }
""" + needle)
needle = """static void prepare_root_boundary(GRef c, int64_t tag, int64_t fn, bool after) {
    if (!prepare_root_watching"""
replace(needle, """static void prepare_root_boundary(GRef c, int64_t tag, int64_t fn, bool after) {
    prepare_body_root_boundary(c, tag, fn, after);
    if (!prepare_root_watching""")
needle = """    prepare_symbol_enabled = getenv("GOOSE_NATIVE_PREPARE_ROOT_PREFIX") != NULL;"""
replace(needle, needle + "\n    load_prepare_body_roots();")
needle = """static void state_verify(GRef p, GRef c) {"""
replace(needle, """static void diagnose_checker_index(int table, StateRows trial, OwnerRows serial) {
    int64_t limit = trial.len > serial.len ? trial.len : serial.len;
    int64_t shared = trial.len < serial.len ? trial.len : serial.len;
    size_t unequal = 0, live_trial = 0, live_serial = 0;
    int64_t last_trial = -1, last_serial = -1;
    SPARSE_REQUIRE(trial.width == serial.width && (trial.width == 4 || trial.width == 8));
    for (int64_t i = 0; i < limit; ++i) {
        const uint8_t *w = i < trial.len ? trial.data + (size_t)i * trial.width : NULL;
        const uint8_t *s = i < serial.len ? owner_row(serial, i, serial.width) : NULL;
        int64_t a = !w ? -1 : trial.width == 4 ? cell32(w, 0) : cell64(w, 0);
        int64_t b = !s ? -1 : serial.width == 4 ? cell32(s, 0) : cell64(s, 0);
        if (a >= 0) last_trial = i;
        if (b >= 0) last_serial = i;
        if (i < shared) unequal += a != b;
        else { live_trial += a >= 0; live_serial += b >= 0; }
    }
    fprintf(stderr, "LIVE_PREP_INDEX %d %zu %zu %zu %" PRId64 " %" PRId64 "\\n",
            table, unequal, live_trial, live_serial, last_trial, last_serial);
}

""" + needle)
needle = """        OwnerRows serial = owner_table(p, c, table);
        if (trial.len != serial.len"""
replace(needle, """        OwnerRows serial = owner_table(p, c, table);
        if (prepare_report_differences &&
            (table == T_C_environment_heads || table == T_C_syntax_lookup))
            diagnose_checker_index(table, trial, serial);
        if (trial.len != serial.len""")
args.output.write_text(source)
