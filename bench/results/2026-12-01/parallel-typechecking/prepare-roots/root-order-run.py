#!/usr/bin/env python3
"""Select the root-order comparison without changing the audit inputs."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "p.add_argument('--profile-checks', action='store_true')"
assert source.count(needle) == 1
source = source.replace(needle, needle +
                        "\np.add_argument('--prepare-root-mode', choices=('receipt', 'early'))")
needle = """            if args.prepare_root_trace:
                assert args.prepare_origins"""
assert source.count(needle) == 1
source = source.replace(needle, """            if args.prepare_root_mode:
                assert args.prepare_origins and args.mapped_declarations
                e['GOOSE_NATIVE_PREPARE_ROOT_MODE'] = args.prepare_root_mode
""" + needle)
args.output.write_text(source)
