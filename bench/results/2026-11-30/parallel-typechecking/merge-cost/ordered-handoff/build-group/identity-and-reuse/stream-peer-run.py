#!/usr/bin/env python3
"""Expose the opt-in peer summary exchange for a continuing worker."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = "p.add_argument('--exchange')"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + "\np.add_argument('--stream-peer', action='store_true')")
anchor = "            if args.exchange:"
assert source.count(anchor) == 1
source = source.replace(anchor, """            if args.stream_peer:
                e['GOOSE_NATIVE_STREAM_PEER'] = '1'
""" + anchor)
args.output.write_text(source)
