#!/usr/bin/env python3
"""Compare the stable-name check and scope writer in the same compiler."""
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

    update("p.add_argument('--compare-isolated-group', action='store_true')",
           """p.add_argument('--compare-isolated-group', action='store_true')
p.add_argument('--scope-variants', nargs='+', choices=('stable','writer','both'), default=[])""")
    update("""        isolated_group = name.endswith('-isolated')""",
           """        name, _, scope_variant = name.partition('-scopes-')
        isolated_group = name.endswith('-isolated')""")
    update("""                if isolated_group:
                    e['GOOSE_GROUP_MIRROR'] = '1'""",
           """                if isolated_group:
                    e['GOOSE_GROUP_MIRROR'] = '1'
                if scope_variant in ('stable', 'both'):
                    e['GOOSE_JOIN_STABLE_SCOPE_NAMES'] = '1'
                if scope_variant in ('writer', 'both'):
                    e['GOOSE_JOIN_SCOPE_WRITER'] = '1'""")
    update("""        if args.require_sibling_application and sibling and regular != 'ordinary':""",
           """        if scope_variant in ('stable', 'both'):
            replica_ok = replica_ok and sum(line.startswith(b'LIVE_STABLE_SCOPE_PREFIX ') for line in lines) == 3
        if scope_variant in ('writer', 'both'):
            replica_ok = replica_ok and sum(line.startswith(b'LIVE_SCOPE_WRITER ') for line in lines) == (3 if jobs > 3 else 0)
        if args.require_sibling_application and sibling and regular != 'ordinary':""")
    update("""                 'install-replay-scratch-group-isolated']
    for index""",
           """                 'install-replay-scratch-group-isolated']
    if args.scope_variants:
        assert args.compare_sibling_bodies
        modes = ['ordinary', 'install-replay-scratch-keyed']
        modes.extend(f'install-replay-scratch-keyed-scopes-{mode}' for mode in args.scope_variants)
    for index""")
    args.output.write_text(source)


if __name__ == '__main__':
    main()
