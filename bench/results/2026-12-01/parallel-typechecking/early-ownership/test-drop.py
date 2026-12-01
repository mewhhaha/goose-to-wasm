#!/usr/bin/env python3
"""Build a test-only source that abandons the second packet after its tape."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = '        fprintf(stderr, "LIVE_EARLY_OWNERSHIP %d\\n", stream_stage);'
assert source.count(needle) == 1
args.output.write_text(source.replace(needle, needle + "\n        if (stream_stage == 1) _exit(80);"))
