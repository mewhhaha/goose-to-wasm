#!/usr/bin/env python3
"""Add a matched keyed-root index arm to the direct worker runner."""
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


point = 'cli.add_argument("--compare-keyed", action="store_true")'
replace(point, point + '''
cli.add_argument("--keyed-index", action="store_true")
cli.add_argument("--compare-index", action="store_true")''')
point = 'assert not args.compare_keyed or not (args.compare_replay or args.compare_split)'
replace(point, point + '''
assert not (args.keyed_index or args.compare_index) or args.keyed_original is not None
assert not args.compare_index or not (args.keyed_index or args.compare_keyed or args.compare_replay or args.compare_split)''')
replace(
    '                 ("direct", "direct-keyed") if args.compare_keyed else ("direct",))',
    '                 ("direct", "direct-keyed") if args.compare_keyed else\n'
    '                 ("direct", "direct-indexed") if args.compare_index else ("direct",))',
)
point = '                    env["GOOSE_NATIVE_KEYED_ORIGINAL"] = str(args.keyed_original)'
replace(point, point + '''
                if args.keyed_index or mode == "direct-indexed":
                    env["GOOSE_NATIVE_KEYED_INDEX"] = "1"''')
args.output.write_text(source)
