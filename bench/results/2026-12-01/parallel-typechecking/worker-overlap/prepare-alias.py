#!/usr/bin/env python3
"""Try the existing closure-capture matcher at the second independent join."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = 'ordered_prelude_mode && getenv("GOOSE_NATIVE_DIRECT_EXTRA_ALIASES")'
assert source.count(needle) == 2
source = source.replace(
    needle,
    '(ordered_prelude_mode || (independent_complete && stream_stage == 1)) &&\n'
    '        getenv("GOOSE_NATIVE_DIRECT_EXTRA_ALIASES")',
)
args.output.write_text(source)
