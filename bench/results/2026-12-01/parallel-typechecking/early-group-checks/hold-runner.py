#!/usr/bin/env python3
"""Compare the early check with an otherwise idle probe of equal duration."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()

    def update(old, new):
        nonlocal source
        assert source.count(old) == 1, old
        source = source.replace(old, new)

    update("p.add_argument('--compare-early-group', type=int)",
           """p.add_argument('--compare-early-group', type=int)
p.add_argument('--group-hold-us', type=int)""")
    update("""        early_group = name.endswith('-group')""",
           """        hold_group = name.endswith('-hold')
        name = name.removesuffix('-hold')
        early_group = name.endswith('-group')""")
    update("""                if early_group:""",
           """                if hold_group:
                    e['GOOSE_GROUP_EARLY_HOLD_US'] = str(args.group_hold_us)
                if early_group:""")
    update("""        modes.append('install-replay-scratch-group')
    for index""",
           """        modes.append('install-replay-scratch-group')
    if args.group_hold_us is not None:
        assert args.compare_early_group is not None and args.no_proof
        modes = ['install-replay-scratch', 'install-replay-scratch-group', 'install-replay-scratch-hold']
    for index""")
    args.output.write_text(source)


if __name__ == '__main__':
    main()
