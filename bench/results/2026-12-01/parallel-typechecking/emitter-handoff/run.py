#!/usr/bin/env python3
"""Exercise the emitter codec while keeping both preceding handoffs pinned."""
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
    "args = p.parse_args()",
    """p.add_argument('--emitter-codec', action='store_true')
args = p.parse_args()
assert not args.emitter_codec or (args.build_capture == 'descendant' and args.exchange)""",
)
replace(
    """                    e['GOOSE_NATIVE_BUILD_DESCENDANT'] = '1'
                    if args.descendant_tails:""",
    """                    e['GOOSE_NATIVE_BUILD_DESCENDANT'] = '1'
                    if args.emitter_codec:
                        e['GOOSE_NATIVE_EMITTER_PEER'] = '1'
                    if args.descendant_tails:""",
)
args.output.write_text(source)
