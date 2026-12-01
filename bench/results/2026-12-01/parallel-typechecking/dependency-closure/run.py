#!/usr/bin/env python3
"""Add a matched replay arm to the direct-launch runner."""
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


point = 'cli.add_argument("--peer-return-roots", type=int)'
replace(point, point + '''
cli.add_argument("--replay-owner", action="store_true")
cli.add_argument("--compare-replay", action="store_true")
cli.add_argument("--trace-charge", action="store_true")
cli.add_argument("--trace-key-source")
cli.add_argument("--audit-wait", action="store_true")''')
point = 'assert args.peer_return_roots is None or args.peer_return_roots in (args.peer_function or [])'
replace(point, point + '''
assert not args.audit_wait or args.project
assert not (args.replay_owner and args.compare_replay)
assert not (args.compare_replay and args.compare_split)
assert not (args.replay_owner or args.compare_replay) or args.peer_return_roots is not None''')
replace(
    '    for mode in (("direct", "direct-split") if args.compare_split else ("direct",))',
    '    for mode in (("direct", "direct-split") if args.compare_split else\n'
    '                 ("direct", "direct-replay") if args.compare_replay else ("direct",))',
)
point = '            if mode.startswith("direct"):\n                env.update'
replace(point, '''            if mode.startswith("direct"):
                if args.replay_owner or mode == "direct-replay":
                    env["GOOSE_NATIVE_REPLAY_PEER_OWNER"] = "1"
                if args.trace_charge:
                    env["GOOSE_NATIVE_BUILD_CHARGE"] = "1"
                if args.trace_key_source:
                    env["GOOSE_NATIVE_DIRECT_KEY_SOURCE"] = args.trace_key_source
                    env["GOOSE_NATIVE_BUILD_FRAMES"] = "1"
                if args.audit_wait:
                    env["GOOSE_NATIVE_DIRECT_AUDIT_WAIT"] = "1"
                env.update''')
args.output.write_text(source)
