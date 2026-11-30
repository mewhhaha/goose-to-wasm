#!/usr/bin/env python3
"""Allow stable body timing in the independent two-worker checkpoint mode."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
old = '                   (!profile_body_frames || (ordered_prelude_mode && getenv("GOOSE_NATIVE_SHADOW_GROUP"))));'
new = '''                   (!profile_body_frames || (independent_complete && !prelude_only && !early_frontend) ||
                    (ordered_prelude_mode && getenv("GOOSE_NATIVE_SHADOW_GROUP"))));'''
assert source.count(old) == 1
args.output.write_text(source.replace(old, new))
