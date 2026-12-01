#!/usr/bin/env python3
"""Select the cloned-body copy experiment."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

needle = """p.add_argument('--prepare-body-roots', type=Path)"""
assert source.count(needle) == 1
source = source.replace(needle, needle + "\np.add_argument('--prepare-copy-root', action='store_true')")
needle = """            if args.prepare_root_trace:
                assert args.prepare_origins"""
assert source.count(needle) == 1
source = source.replace(needle, """            if args.prepare_copy_root:
                assert args.prepare_body_roots
                e['GOOSE_NATIVE_PREPARE_COPY_ROOT'] = '1'
""" + needle)
args.output.write_text(source)
