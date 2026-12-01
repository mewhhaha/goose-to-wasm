#!/usr/bin/env python3
"""Enable slot scouting in the worker invocation of the guarded runner."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "            if mirror:\n"
assert source.count(needle) == 1
args.output.write_text(source.replace(needle, "            e['GOOSE_NATIVE_ARENA_SLOTS'] = '1'\n" + needle))
