#!/usr/bin/env python3
"""Add the optional diagnostic check after a direct worker's first packet."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = "p.add_argument('--stream-callee', type=int, default=1037136)"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + "\np.add_argument('--direct-next', type=int)")
anchor = "assert not (args.copied and (args.freeze or args.compare_freeze))"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + "\nassert args.direct_next is None or args.copied")
anchor = "            if args.exchange:"
assert source.count(anchor) == 1
source = source.replace(anchor, """            if args.direct_next is not None:
                e['GOOSE_NATIVE_DIRECT_NEXT_BODY'] = str(args.direct_next)
""" + anchor)
args.output.write_text(source)
