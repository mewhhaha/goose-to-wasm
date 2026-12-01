#!/usr/bin/env python3
"""Compare partial arena backing with copied and fully backed layouts."""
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

    update("""               choices=('backed', 'isolated', 'isolated-backed', 'stable', 'combined'), default=[])""",
           """               choices=('backed', 'isolated', 'isolated-backed', 'stable', 'combined',
                        'scratch', 'scratch-stable', 'scratch-isolated'), default=[])
p.add_argument('--scratch-arena-plan', type=Path)""")
    update("""        backed = name.endswith('-backed')
        name = name.removesuffix('-backed')""",
           """        partial = name.endswith('-partial')
        name = name.removesuffix('-partial')
        backed = name.endswith('-backed')
        name = name.removesuffix('-backed')""")
    update("""                if arena:
                    e['GOOSE_NATIVE_LIVE_ARENAS'] = str((args.arena_plan or snapshot).resolve())""",
           """                if arena:
                    e['GOOSE_NATIVE_LIVE_ARENAS'] = str((args.arena_plan or snapshot).resolve())
                if partial:
                    assert args.scratch_arena_plan is not None
                    e['GOOSE_NATIVE_LIVE_ARENAS'] = str(args.scratch_arena_plan.resolve())
                    e['GOOSE_JOIN_BORROW_SCRATCH'] = '1'""")
    update("""        if arena and regular != 'ordinary':""",
           """        if partial:
            replica_ok = replica_ok and any(line.startswith(b'LIVE_ARENA_PARTIAL ') for line in lines)
            replica_ok = replica_ok and not any(line.startswith(b'LIVE_ARENA_BORROW ') for line in lines)
        if arena and regular != 'ordinary':""")
    update("""                        stable='keyed-scopes-stable', combined='keyed-backed-scopes-stable')""",
           """                        stable='keyed-scopes-stable', combined='keyed-backed-scopes-stable',
                        scratch='keyed-partial', **{'scratch-stable': 'keyed-partial-scopes-stable',
                                                   'scratch-isolated': 'group-isolated-partial'})""")
    args.output.write_text(source)


if __name__ == '__main__':
    main()
