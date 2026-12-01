#!/usr/bin/env python3
"""Pair duplicate symbols attached to already matched post-launch nodes."""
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
    "        cell64(worker, 16) != node || cell64(prior, 16) != node ||",
    "        !known_id_equal(O_NODES, cell64(worker, 16), node) || cell64(prior, 16) != node ||",
)
needle = "static void live_capture_aliases(GRef p, GRef c);"
replace(needle, Path(__file__).with_name("declarations.c").read_text() + "\n" + needle)
needle = "        live_capture_aliases(p, c);\n    free(types_used);"
replace(needle, """        live_capture_aliases(p, c);
    if (getenv("GOOSE_NATIVE_MAPPED_DECLARATIONS"))
        mapped_declaration_aliases(p, c);
    free(types_used);""")
args.output.write_text(source)
