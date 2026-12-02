#!/usr/bin/env python3
"""Rotate the two CLI launches with the same four-packet checker."""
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
        "p.add_argument('--compare-late-cli', action='store_true')\n"
        "p.add_argument('--compare-late-cli-harvest', action='store_true')\n"
        "p.add_argument('--compare-member-observers', action='store_true')")
replace("                 'install-explain-prefix-private-huge-member-leaves': 'prefix'}.get(mode)",
        """                 'install-explain-prefix-private-huge-cli-early': 'prefix',
                 'install-explain-prefix-private-huge-cli-after': 'prefix',
                 'install-explain-prefix-private-huge-cli-defer': 'prefix',
                 'install-explain-prefix-private-huge-member-leaves': 'prefix'}.get(mode)""")
replace("        if args.compare_member_observers or args.compare_member_mirror:",
        """        if args.compare_late_cli or args.compare_late_cli_harvest:
            action = arm.split('-cli-', 1)[-1] if '-cli-' in arm else 'trace'
            e['GOOSE_FIRST_CLI_SLICE'] = 'after' if action == 'defer' else action
            e.pop('GOOSE_FIRST_CLI_DEFER_REAP', None)
            if action == 'defer':
                e['GOOSE_FIRST_CLI_DEFER_REAP'] = '1'
        if args.compare_member_observers or args.compare_member_mirror:""")
replace("        preparation = 'huge' if '-huge-member-' in arm else preparations.get(arm, args.pair_image)",
        """        preparation = ('huge' if '-huge-member-' in arm or '-huge-cli-' in arm
                       else preparations.get(arm, args.pair_image))""")
replace("    for index in range(args.rounds if args.only is None else 0):",
        """    if args.compare_late_cli or args.compare_late_cli_harvest:
        assert args.member_dense and args.compare_node_image == 'huge'
        assert not (args.compare_late_cli and args.compare_late_cli_harvest)
        private = 'install-explain-prefix-private-huge'
        choices = ('after', 'defer') if args.compare_late_cli_harvest else ('early', 'after')
        modes = [private, *(f'{private}-cli-{mode}' for mode in choices)]
    for index in range(args.rounds if args.only is None else 0):""")
args.output.write_text(source)
