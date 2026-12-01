#!/usr/bin/env python3
"""Pass a body snapshot plan to the checker diagnostic."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

needle = """p.add_argument('--prepare-root-prefix', action='store_true')"""
assert source.count(needle) == 1
source = source.replace(needle, needle + "\np.add_argument('--prepare-body-roots', type=Path)")
needle = """            if args.prepare_root_trace:
                assert args.prepare_origins"""
assert source.count(needle) == 1
source = source.replace(needle, """            if args.prepare_body_roots:
                assert args.prepare_root_prefix
                e['GOOSE_NATIVE_PREPARE_BODY_ROOTS'] = str(args.prepare_body_roots.resolve())
""" + needle)
args.output.write_text(source)
