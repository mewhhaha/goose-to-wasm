#!/usr/bin/env python3
"""Patch the direct node-extra index while preserving hashed key order."""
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


point = "static void direct_rebuild_indexes(GRef p, int64_t max, int64_t indexed) {"
replace(point, Path(__file__).with_name("extras.c").read_text() + "\n" + point)
replace("    state_extra_index(&direct_program);\n    if (spec_started)",
        """    if (!direct_patchwise_active() || !direct_patch_extra_index(&direct_program))
        state_extra_index(&direct_program);
    if (spec_started)""")
args.output.write_text(source)
