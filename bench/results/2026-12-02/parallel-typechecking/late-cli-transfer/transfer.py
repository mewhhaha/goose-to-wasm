#!/usr/bin/env python3
"""Add the node transfer probe to the existing CLI continuation."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("helper", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


anchor = "static FirstCliStamp first_cli_enter(GRef p, GRef c, int64_t target, GRef list_ref, int64_t token) {"
replace(anchor, args.helper.read_text() + "\n" + anchor)
replace("    cli_export_begin(p, c);", "    cli_transfer_before(p, c);\n    cli_export_begin(p, c);")
replace("    const uint64_t end = first_delta_ns();\n    GRef p = stamp->program, c = stamp->checker;",
        "    const uint64_t end = first_delta_ns();\n    GRef p = stamp->program, c = stamp->checker;\n"
        "    cli_transfer_after(p, c);")
replace("    cli_export_launch(p, c);", "    cli_export_launch(p, c);\n    cli_transfer_open();")
args.output.write_text(source)
