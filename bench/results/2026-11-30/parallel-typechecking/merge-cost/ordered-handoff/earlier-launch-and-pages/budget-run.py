#!/usr/bin/env python3
"""Change the bound on generated expansion nodes for the fallback diagnostic."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = "p.add_argument('--expansion-ledger', action='store_true')"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + "\np.add_argument('--expansion-limit', type=int, default=1000000)")
anchor = "'--expansion-node-limit', '1000000'"
assert source.count(anchor) == 1
source = source.replace(anchor, "'--expansion-node-limit', str(args.expansion_limit)")
args.output.write_text(source)
