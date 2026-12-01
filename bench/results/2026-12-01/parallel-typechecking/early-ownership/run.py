#!/usr/bin/env python3
"""Compare packet-first and ownership-first worker publication."""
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


needle = "p.add_argument('--index-bounds', action='store_true')"
replace(needle, needle + """
p.add_argument('--early-ownership', action='store_true')
p.add_argument('--compare-early-ownership', action='store_true')
p.add_argument('--expect-abandoned-packet', action='store_true')""")
needle = "        index_encode = args.index_encode or name.endswith('-index-encode')"
replace(needle, """        early_ownership = args.early_ownership or name.endswith('-early-ownership')
        name = name.removesuffix('-early-ownership')
""" + needle)
needle = """            if pack_split:
                e['GOOSE_NATIVE_PACK_SPLIT'] = '1'"""
replace(needle, needle + """
            if early_ownership:
                e['GOOSE_NATIVE_EARLY_OWNERSHIP'] = '1'""")
needle = "        if prelude and regular != 'ordinary':\n            wanted ="
replace(needle, """        if args.expect_abandoned_packet:
            assert regular == 'install' and early_ownership and args.only == 'install'
            wanted = [(0, 1028193, 1)]
""" + needle)
needle = "        if index_encode and regular != 'ordinary' and not args.expect_sparse_reject:"
replace(needle, """        if early_ownership and regular != 'ordinary' and not args.expect_sparse_reject:
            markers = sorted(line.split()[1] for line in lines if line.startswith(b'LIVE_EARLY_OWNERSHIP '))
            replica_ok = replica_ok and markers == [b'0', b'1']
            if args.expect_abandoned_packet:
                replica_ok = replica_ok and b'NATIVE_WORKER_REJECTED 80 0\\n' in lines
""" + needle)
needle = "        if index_tails and regular != 'ordinary' and not args.expect_sparse_reject:"
replace(needle, "        expected_packets = 1 if args.expect_abandoned_packet else 2\n" + needle)
for old, new in (
    ("sum(int(row[0]) == 37 for row in counts) == 2",
     "sum(int(row[0]) == 37 for row in counts) == expected_packets"),
    ("markers = sum(line.startswith(b'LIVE_BODY_INDEX_BOUNDS ') for line in lines)\n"
     "            replica_ok = replica_ok and markers == 2",
     "markers = sum(line.startswith(b'LIVE_BODY_INDEX_BOUNDS ') for line in lines)\n"
     "            replica_ok = replica_ok and markers == expected_packets"),
    ("markers == (2 if jobs > 2 else 0)", "markers == (expected_packets if jobs > 2 else 0)"),
    ("markers == (2 if jobs > 1 else 0)", "markers == (expected_packets if jobs > 1 else 0)"),
    ("sum(line.startswith(b'LIVE_BODY_PUBLICATION') for line in lines) == 2",
     "sum(line.startswith(b'LIVE_BODY_PUBLICATION') for line in lines) == expected_packets"),
):
    replace(old, new)
needle = """    if args.compare_index_encode:
        modes.append('install-index-encode')"""
replace(needle, needle + """
    if args.compare_early_ownership:
        modes.append('install-early-ownership')""")
args.output.write_text(source)
