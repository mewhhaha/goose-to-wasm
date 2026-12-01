#!/usr/bin/env python3
"""Compare the early checker with and without the ordered worker image."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()

    def update(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    update("p.add_argument('--compare-early-group', type=int)",
           """p.add_argument('--compare-early-group', type=int)
p.add_argument('--compare-isolated-group', action='store_true')""")
    update("""        early_group = name.endswith('-group')""",
           """        isolated_group = name.endswith('-isolated')
        name = name.removesuffix('-isolated')
        early_group = name.endswith('-group')""")
    update("""                    e['GOOSE_GROUP_EARLY_INSTALL'] = '1'""",
           """                    e['GOOSE_GROUP_EARLY_INSTALL'] = '1'
                if isolated_group:
                    e['GOOSE_GROUP_MIRROR'] = '1'""")
    update("""            replica_ok = replica_ok and markers == (3 if triple else 2)""",
           """            isolated = b'LIVE_EARLY_ROOT_IMAGE ' in proc.stderr
            replica_ok = replica_ok and markers == (3 if triple else 2) + int(isolated)
            if isolated_group:
                replica_ok = replica_ok and isolated""")
    update("""        modes.append('install-replay-scratch-group')
    for index""",
           """        modes.append('install-replay-scratch-group')
    if args.compare_isolated_group:
        assert args.compare_early_group is not None
        modes = ['ordinary', 'install-replay-scratch-keyed', 'install-replay-scratch-group',
                 'install-replay-scratch-group-isolated']
    for index""")
    args.output.write_text(source)


if __name__ == '__main__':
    main()
