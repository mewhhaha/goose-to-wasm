#!/usr/bin/env python3
"""Measure scratch retirement while keeping the same checker configuration."""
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


replace("args = p.parse_args()", """p.add_argument('--retire', action='store_true')
p.add_argument('--compare-retire', action='store_true')
args = p.parse_args()
assert not (args.retire or args.compare_retire) or args.arena""")
replace("        rehome = args.rehome", """        retire = args.retire or name.endswith('-retired')
        name = name.removesuffix('-retired')
        rehome = args.rehome""")
replace("                if arena:\n                    e['GOOSE_NATIVE_LIVE_ARENAS']",
        """                if retire:
                    e['GOOSE_NATIVE_LIVE_ARENA_RETIRE'] = '1'
                if arena:
                    e['GOOSE_NATIVE_LIVE_ARENAS']""")
replace("        if pack_split and regular", """        if retire and regular != 'ordinary':
            retired = [line.split()[1:] for line in lines if line.startswith(b'LIVE_ARENA_RETIRE ')]
            replica_ok = replica_ok and any(int(moved[0]) > 0 for moved in retired)
        if pack_split and regular""")
replace("    if args.compare_body_publication:\n        modes", """    if args.compare_retire:
        modes.append('install-retired')
        if args.compare_rehome:
            modes.append('install-rehome-retired')
    if args.compare_body_publication:
        modes""")
args.output.write_text(source)
