#!/usr/bin/env python3
"""Compare post-check remapping against the same file-backed arena."""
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


replace("args = p.parse_args()", """p.add_argument('--rehome', action='store_true')
p.add_argument('--compare-rehome', action='store_true')
args = p.parse_args()
assert not (args.rehome or args.compare_rehome) or args.arena""")
replace("        arena = args.arena", """        rehome = args.rehome or name.endswith('-rehome')
        name = name.removesuffix('-rehome')
        arena = args.arena""")
replace("                if arena:\n                    e['GOOSE_NATIVE_LIVE_ARENAS']",
        """                if rehome:
                    e['GOOSE_NATIVE_LIVE_ARENA_REHOME'] = '1'
                if arena:
                    e['GOOSE_NATIVE_LIVE_ARENAS']""")
replace("        if pack_split and regular", """        if rehome and regular == 'install':
            moved = [line.split()[1:] for line in lines if line.startswith(b'LIVE_ARENA_REHOME ')]
            replica_ok = replica_ok and len(moved) == 1 and int(moved[0][0]) > 0 and moved[0][0] == moved[0][1]
        if pack_split and regular""")
replace("    if args.compare_body_publication:\n        modes", """    if args.compare_rehome:
        modes.append('install-rehome')
    if args.compare_body_publication:
        modes""")
args.output.write_text(source)
