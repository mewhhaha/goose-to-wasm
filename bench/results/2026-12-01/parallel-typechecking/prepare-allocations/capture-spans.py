#!/usr/bin/env python3
"""Pair closure-owned allocations after structural capture matching."""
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


needle = "static void live_capture_aliases(GRef p, GRef c) {"
replace(needle, Path(__file__).with_name("capture-spans.c").read_text() + "\n" + needle)
needle = """        if (match_rewrite(&match, a, b, 0)) {
            ++accepted;
            match.size = 0;"""
replace(needle, needle + """
            if (getenv("GOOSE_NATIVE_CAPTURE_OWNER_SPANS"))
                captured_owner_spans(raw_key, key, nodes_used, scopes_used);""")
args.output.write_text(source)
