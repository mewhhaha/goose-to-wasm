#!/usr/bin/env python3
"""Allow expansion accounting with the dual launch image."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "    assert args.dual and not args.expansion_ledger"
assert source.count(needle) == 1
args.output.write_text(source.replace(needle, "    assert args.dual"))
