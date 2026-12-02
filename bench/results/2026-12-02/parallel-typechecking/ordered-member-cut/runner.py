#!/usr/bin/env python3
"""Compare the ordered return cuts against the same dense control."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace("p.add_argument('--compare-member-observers', action='store_true')",
        "p.add_argument('--compare-member-cuts', action='store_true')\n"
        "p.add_argument('--compare-member-observers', action='store_true')")
replace("                 'install-explain-prefix-private-huge-member-leaves': 'prefix'}.get(mode)",
        """                 'install-explain-prefix-private-huge-member-return-headers': 'prefix',
                 'install-explain-prefix-private-huge-member-return-infer': 'prefix',
                 'install-explain-prefix-private-huge-member-leaves': 'prefix'}.get(mode)""")
replace("        if args.compare_member_observers or args.compare_member_mirror:",
        """        if args.compare_member_cuts:
            e.pop('GOOSE_FIRST_MEMBER_PROBE', None)
            e.pop('GOOSE_FIRST_MEMBER_RETURN', None)
            if '-member-return-' in arm:
                e['GOOSE_FIRST_MEMBER_RETURN'] = arm.split('-member-return-', 1)[1]
        if args.compare_member_observers or args.compare_member_mirror:""")
replace("    for index in range(args.rounds if args.only is None else 0):",
        """    if args.compare_member_cuts:
        assert args.member_dense and args.compare_node_image == 'huge'
        private = 'install-explain-prefix-private-huge'
        modes = [private, f'{private}-member-return-headers', f'{private}-member-return-infer']
    for index in range(args.rounds if args.only is None else 0):""")
args.output.write_text(source)
