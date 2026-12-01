#!/usr/bin/env python3
"""Compare guarded copies with the full set of borrowed checker arenas."""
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

    update("""p.add_argument('--scope-variants', nargs='+', choices=('stable','writer','both'), default=[])""",
           """p.add_argument('--scope-variants', nargs='+', choices=('stable','writer','both'), default=[])
p.add_argument('--layout-variants', nargs='+',
               choices=('backed', 'isolated', 'isolated-backed', 'stable', 'combined'), default=[])""")
    update("""        name, _, scope_variant = name.partition('-scopes-')
        isolated_group = name.endswith('-isolated')""",
           """        name, _, scope_variant = name.partition('-scopes-')
        backed = name.endswith('-backed')
        name = name.removesuffix('-backed')
        isolated_group = name.endswith('-isolated')""")
    update("""        arena = args.arena or name.endswith('-arena')""",
           """        arena = args.arena or backed or name.endswith('-arena')""")
    update("""        if shard_copy and regular != 'ordinary' and jobs > 1:""",
           """        if shard_copy and regular != 'ordinary' and jobs > 1 and (not arena or args.expect_arena_copy):""")
    update("""        modes.extend(f'install-replay-scratch-keyed-scopes-{mode}' for mode in args.scope_variants)
    for index""",
           """        modes.extend(f'install-replay-scratch-keyed-scopes-{mode}' for mode in args.scope_variants)
    if args.layout_variants:
        assert args.compare_sibling_bodies and args.compare_early_group is not None
        variants = dict(backed='keyed-backed', isolated='group-isolated',
                        **{'isolated-backed': 'group-isolated-backed'},
                        stable='keyed-scopes-stable', combined='keyed-backed-scopes-stable')
        modes = ['ordinary', 'install-replay-scratch-keyed', *
                 (f'install-replay-scratch-{variants[mode]}' for mode in args.layout_variants)]
    for index""")
    args.output.write_text(source)


if __name__ == '__main__':
    main()
