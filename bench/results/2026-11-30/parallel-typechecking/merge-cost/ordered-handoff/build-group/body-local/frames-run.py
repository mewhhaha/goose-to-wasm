#!/usr/bin/env python3
"""Enable source attribution in a single build descendant diagnosis."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
old = """p.add_argument('--build-hash', action='store_true')"""
assert source.count(old) == 1
source = source.replace(old, old + "\np.add_argument('--build-frames', action='store_true')")
old = """            if args.build_hash:
                e['GOOSE_NATIVE_BUILD_HASH'] = '1'"""
assert source.count(old) == 1
source = source.replace(old, old + """\n            if args.build_frames:
                e['GOOSE_NATIVE_BUILD_FRAMES'] = '1'""")
args.output.write_text(source)
