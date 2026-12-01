#!/usr/bin/env python3
"""Add an alternating early-body arm to the frozen Blot2 comparison."""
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

    update("p.add_argument('--compare-sibling-bodies', action='store_true')",
           """p.add_argument('--compare-sibling-bodies', action='store_true')
p.add_argument('--compare-early-group', type=int)""")
    update("""        keyed = name.endswith('-keyed')
        name = name.removesuffix('-keyed')""", """        early_group = name.endswith('-group')
        name = name.removesuffix('-group')
        keyed = name.endswith('-keyed')
        name = name.removesuffix('-keyed')""")
    update("""                e['GOOSE_LEASE_EXCHANGE'] = 'ready:' + ','.join(map(str, tokens))""",
           """                e['GOOSE_LEASE_EXCHANGE'] = 'ready:' + ','.join(map(str, tokens))
                if early_group:
                    e['GOOSE_GROUP_EARLY_CHECK'] = str(args.compare_early_group)
                    e['GOOSE_GROUP_EARLY_INSTALL'] = '1'""")
    update("""        modes = ['ordinary', 'install-replay-scratch', 'install-replay-scratch-keyed']
    for index""",
           """        modes = ['ordinary', 'install-replay-scratch', 'install-replay-scratch-keyed']
    if args.compare_early_group is not None:
        assert args.compare_sibling_bodies
        modes.append('install-replay-scratch-group')
    for index""")
    args.output.write_text(source)


if __name__ == '__main__':
    main()
