#!/usr/bin/env python3
"""Compare indexed workers with a selected extra set of receipt targets."""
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


point = 'cli.add_argument("--compare-index", action="store_true")'
replace(point, point + '''
cli.add_argument("--compare-extra-root", type=int, action="append", default=[])''')
point = 'compiler = args.compiler.resolve(strict=True)'
replace(point, '''assert not args.compare_extra_root or (args.keyed_index and
    not (args.compare_index or args.compare_keyed or args.compare_replay or args.compare_split))
''' + point)
replace('                 ("direct", "direct-indexed") if args.compare_index else ("direct",))',
        '                 ("direct", "direct-indexed") if args.compare_index else\n'
        '                 ("direct", "direct-extra") if args.compare_extra_root else ("direct",))')
point = '            if mode.startswith("direct"):\n                if args.keyed_original'
replace(point, '''            if mode.startswith("direct"):
                extra_roots = args.compare_extra_root if mode == "direct-extra" else []
                if args.keyed_original''')
replace('                if args.peer_function:\n                    functions = {110362, 662868, 680443, 812117, *args.peer_function}',
        '                if args.peer_function or extra_roots:\n'
        '                    functions = {110362, 662868, 680443, 812117, *(args.peer_function or []), *extra_roots}')
replace('                if args.peer_return_roots:\n'
        '                    env["GOOSE_NATIVE_DIRECT_RETURN_ROOTS"] = ",".join(map(str, args.peer_return_roots))',
        '                if args.peer_return_roots or extra_roots:\n'
        '                    env["GOOSE_NATIVE_DIRECT_RETURN_ROOTS"] = ",".join(map(str, [*args.peer_return_roots, *extra_roots]))')
args.output.write_text(source)
