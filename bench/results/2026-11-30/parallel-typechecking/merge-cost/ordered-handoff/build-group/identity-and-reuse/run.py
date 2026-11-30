#!/usr/bin/env python3
"""Enable ordered callee exchange while auditing the larger Blot2 group."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = 'args = p.parse_args()'
assert source.count(needle) == 1
source = source.replace(needle, "p.add_argument('--exchange')\n" + needle)
needle = '            if args.profile_parts:'
assert source.count(needle) == 1
source = source.replace(needle, "            if args.exchange:\n                e.update(GOOSE_LEASE_EXCHANGE=args.exchange, GOOSE_PEER_CLOSE_AT_DEMAND='1')\n" + needle)
args.output.write_text(source)
