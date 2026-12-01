#!/usr/bin/env python3
"""Compare serial and overlapped complete encoding with incremental receipts."""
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


needle = """p.add_argument('--compare-continuation', action='store_true')"""
replace(needle, needle + """
p.add_argument('--overlap-encode', action='store_true')
p.add_argument('--compare-encode', action='store_true')""")
needle = """        delta = args.continued_delta or name.endswith('-delta')"""
replace(needle, """        overlap = args.overlap_encode or name.endswith('-overlap')
        name = name.removesuffix('-overlap')
""" + needle)
needle = """                e['GOOSE_NATIVE_CONTINUED_DELTA'] = '1'"""
replace(needle, needle + """
            if overlap:
                assert delta
                e['GOOSE_NATIVE_CONTINUE_OVERLAP'] = '1'""")
needle = """        if args.direct_first and regular != 'ordinary':
            replica_ok"""
replace(needle, """        if overlap and regular == 'install':
            replica_ok = replica_ok and lines.count(b'LIVE_CONTINUE_ENCODER\\n') == 1
""" + needle)
needle = """        modes.append('install-delta')"""
replace(needle, needle + """
    if args.compare_encode:
        assert args.continue_prepare and args.continued_delta and args.no_proof and not args.only
        assert not args.overlap_encode
        modes.append('install-overlap')""")
args.output.write_text(source)
