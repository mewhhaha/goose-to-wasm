#!/usr/bin/env python3
"""Compare the ordered-check shadow with and without the call journal."""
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


point = 'cli.add_argument("--direct-list-audit", action="store_true")'
replace(point, point + '\ncli.add_argument("--compare-direct-edge-journal", action="store_true")\ncli.add_argument("--compare-root-action-journal", action="store_true")')
point = 'compiler = args.compiler.resolve(strict=True)'
replace(point, '''assert not args.compare_direct_edge_journal or (args.project and not (
    args.direct_edge_journal or args.compare_extra_root or args.compare_index or
    args.compare_keyed or args.compare_replay or args.compare_split or args.compare_root_action_journal))
assert not args.compare_root_action_journal or (args.project and args.direct_edge_journal and not (
    args.root_action_journal or args.compare_extra_root or args.compare_index or args.compare_keyed or
    args.compare_replay or args.compare_split))
''' + point)
replace('                 ("direct", "direct-extra") if args.compare_extra_root else ("direct",))',
        '                 ("direct", "direct-extra") if args.compare_extra_root else\n'
        '                 ("direct", "direct-edges") if args.compare_direct_edge_journal else\n'
        '                 ("direct", "direct-roots") if args.compare_root_action_journal else ("direct",))')
replace('                if args.direct_edge_journal:\n                    env["GOOSE_NATIVE_DIRECT_EDGE_JOURNAL"] = "1"',
        '                if args.direct_edge_journal or mode == "direct-edges":\n'
        '                    env["GOOSE_NATIVE_DIRECT_EDGE_JOURNAL"] = "1"')
replace('                if args.root_action_journal:\n'
        '                    env["GOOSE_NATIVE_ROOT_ACTION_JOURNAL"] = "1"',
        '                if args.root_action_journal or mode == "direct-roots":\n'
        '                    env["GOOSE_NATIVE_ROOT_ACTION_JOURNAL"] = "1"')
args.output.write_text(source)
