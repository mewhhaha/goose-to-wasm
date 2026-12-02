#!/usr/bin/env python3
"""Publish node-indexed nonnegative facts in the existing writer lane."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


for prefix, settings in (("", "getenv"), ("first_", "combined_first_getenv")):
    original = f"sizeof {prefix}concurrent_value_tables / sizeof *{prefix}concurrent_value_tables];"
    replace(original, original[:-2] + " + 1];")
    original = f"static bool {prefix}concurrent_table(int table) {{\n"
    replace(original, original + f'''    if (table == T_C_node_nonnegative)
        return {settings}("GOOSE_JOIN_FACTS_WRITER") != NULL;
''')
    original = f'''        started = pthread_create(&writer, NULL, {prefix}apply_concurrent, &concurrent) == 0;'''
    replace(original, f'''        // A node-indexed table reads finalized maps and writes only its own array.
        // Reserve storage on the coordinator before the writer starts.
        if ({prefix}concurrent_table(T_C_node_nonnegative))
            concurrent.plans[concurrent.count++] = {prefix}state_prepare_plain(T_C_node_nonnegative, -1);
''' + original)

args.output.write_text(source)
