#!/usr/bin/env python3
"""Measure every field mismatch while keeping the diagnostic run a rejection."""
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


needle = "static void live_verify_nodes(GRef p, GRef c) {"
replace(needle, Path(__file__).with_name("differences.c").read_text() + "\n" + needle)
needle = """    OwnerRows serial = owner_table(p, c, T_P_nodes);
    if (serial.len != live_projected_len) checkpoint_node_lengths(serial);"""
replace(needle, """    OwnerRows serial = owner_table(p, c, T_P_nodes);
    prepare_report_differences = prepare_origin_trace() &&
                                 getenv("GOOSE_NATIVE_PREPARE_DIFFERENCES");
    if (prepare_report_differences) {
        prepare_node_differences(serial);
        prepare_symbol_differences(p, c);
        return;
    }
    if (serial.len != live_projected_len) checkpoint_node_lengths(serial);""")
replace("    if (compare_root_lists) verify_root_lists(p, c);",
        "    if (compare_root_lists && !prepare_report_differences) verify_root_lists(p, c);")
needle = """    if (!differing) save_checkpoint_map();
    SPARSE_REQUIRE(!differing || getenv("GOOSE_NATIVE_STATE_DIAGNOSTICS") != NULL);"""
replace(needle, """    if (prepare_report_differences) {
        if (compare_root_lists) verify_root_lists(p, c);
        abort();
    }
""" + needle)
args.output.write_text(source)
