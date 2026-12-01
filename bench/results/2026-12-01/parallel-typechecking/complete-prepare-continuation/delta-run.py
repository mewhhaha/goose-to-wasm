#!/usr/bin/env python3
"""Select incremental continuation tracking and check all published receipts."""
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


needle = """p.add_argument('--continue-prepare', action='store_true')"""
replace(needle, needle + """
p.add_argument('--continued-delta', action='store_true')
p.add_argument('--compare-continuation', action='store_true')""")
needle = """        alternate = name.endswith('-alternate')"""
replace(needle, """        delta = args.continued_delta or name.endswith('-delta')
        name = name.removesuffix('-delta')
""" + needle)
needle = """            e['GOOSE_NATIVE_CONTINUE_PREPARE'] = '1'"""
replace(needle, needle + """
            if delta:
                e['GOOSE_NATIVE_CONTINUED_DELTA'] = '1'""")
needle = """        expected_packets = 1 if args.expect_abandoned_packet else 2"""
replace(needle, needle + """
        continued = args.continue_prepare and regular == 'install'
        encoded_packets = expected_packets + int(continued)""")
needle = """            replica_ok = replica_ok and markers == [b'0', b'1']"""
replace(needle, """            replica_ok = replica_ok and markers == ([b'0', b'1', b'2'] if continued else [b'0', b'1'])""")
replace("""sum(int(row[0]) == 37 for row in counts) == expected_packets""",
        """sum(int(row[0]) == 37 for row in counts) == encoded_packets""")
replace("""== (expected_packets if jobs > 1 else 0)""", """== (encoded_packets if jobs > 1 else 0)""")
replace("""== (expected_packets if jobs > 2 else 0)""", """== (encoded_packets if jobs > 2 else 0)""")
needle = """    modes = ['ordinary', 'install']"""
replace(needle, needle + """
    if args.compare_continuation:
        assert args.continue_prepare and args.no_proof and not args.only
        assert not args.continued_delta and not args.dual_hybrid_plan
        modes.append('install-delta')""")
args.output.write_text(source)
