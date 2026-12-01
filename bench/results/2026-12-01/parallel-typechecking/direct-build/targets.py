#!/usr/bin/env python3
"""Try receipts for large repeated bodies with launch-stable function IDs."""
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


point = "static int direct_build_mode;"
replace(point, point + "\nstatic int direct_peer_functions;")
point = """    build_peer_mode = getenv("GOOSE_NATIVE_BUILD_DESCENDANT") != NULL;"""
replace(point, point + """
    direct_peer_functions = direct_build_mode && getenv("GOOSE_NATIVE_DIRECT_FUNCTIONS");""")
point = """    size_t left = 0, right = peer->count;
    while (left < right) {"""
replace(point, """    if (direct_peer_functions) token = target;
""" + point)
point = """    if (!build_peer_mode || !getenv("GOOSE_NATIVE_EMITTER_PEER")) return 0;"""
replace(point, point + """
    if (direct_peer_functions && peer_exchange) {
        for (size_t i = 0; i < peer_exchange->count; ++i)
            if (peer_exchange->tokens[i] == function) return 1;
    }""")
args.output.write_text(source)
