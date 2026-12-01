#!/usr/bin/env python3
"""Select stable source tokens for sibling summaries before measuring."""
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


needle = "p.add_argument('--profile-overlap', action='store_true')"
replace(needle, needle + """
p.add_argument('--sibling-peers', type=lambda value: sorted(set(map(int, value.split(',')))))
p.add_argument('--require-sibling-application', action='store_true')
p.add_argument('--compare-sibling-peers', action='store_true')""")
needle = "        early_ownership = args.early_ownership or name.endswith('-early-ownership')"
replace(needle, """        sibling = args.sibling_peers and (
            not args.compare_sibling_peers or name.endswith('-sibling-peers'))
        name = name.removesuffix('-sibling-peers')
""" + needle)
needle = """            if args.exchange:
                e.update(GOOSE_LEASE_EXCHANGE=args.exchange, GOOSE_PEER_CLOSE_AT_DEMAND='1')"""
replace(needle, needle + """
            if sibling:
                assert dual and args.root_input and not args.exchange
                e['GOOSE_NATIVE_SIBLING_REUSE'] = '1'
                e['GOOSE_LEASE_EXCHANGE'] = 'ready:' + ','.join(map(str, args.sibling_peers))""")
needle = "        shadow = args.shadow_group and regular != 'ordinary'"
replace(needle, """        if args.require_sibling_application and sibling and regular != 'ordinary':
            replica_ok = replica_ok and any(line.startswith(b'LIVE_CALLEE_REUSE ') for line in lines)
""" + needle)
needle = "    if args.compare_early_ownership:"
replace(needle, """    if args.compare_sibling_peers:
        assert args.sibling_peers and args.no_proof
        modes.append('install-sibling-peers')
""" + needle)
args.output.write_text(source)
