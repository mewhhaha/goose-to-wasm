#!/usr/bin/env python3
"""Compare the same direct worker with and without keyed specialization reuse."""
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


point = 'cli.add_argument("--audit-wait", action="store_true")'
replace(point, point + '''
cli.add_argument("--keyed-original", type=int)
cli.add_argument("--compare-keyed", action="store_true")''')
point = 'assert not args.audit_wait or args.project'
replace(point, point + '''
assert not args.compare_keyed or args.keyed_original is not None
assert not args.compare_keyed or not (args.compare_replay or args.compare_split)''')
replace(
    '                 ("direct", "direct-replay") if args.compare_replay else ("direct",))',
    '                 ("direct", "direct-replay") if args.compare_replay else\n'
    '                 ("direct", "direct-keyed") if args.compare_keyed else ("direct",))',
)
point = '            if mode.startswith("direct"):\n                if args.replay_owner'
replace(point, '''            if mode.startswith("direct"):
                if args.keyed_original is not None and (not args.compare_keyed or mode == "direct-keyed"):
                    env["GOOSE_NATIVE_KEYED_ORIGINAL"] = str(args.keyed_original)
                if args.replay_owner''')
args.output.write_text(source)
