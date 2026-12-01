#!/usr/bin/env python3
"""Select the speculative prefix in the prepare diagnostic."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


needle = """p.add_argument('--prepare-root-mode', choices=('receipt', 'early'))"""
replace(needle, needle + "\np.add_argument('--prepare-root-prefix', action='store_true')")
needle = """            if args.prepare_root_trace:
                assert args.prepare_origins"""
replace(needle, """            if args.prepare_root_prefix:
                assert args.prepare_root_mode == 'early' and args.prepare_differences
                e['GOOSE_NATIVE_PREPARE_ROOT_PREFIX'] = '1'
""" + needle)
args.output.write_text(source)
