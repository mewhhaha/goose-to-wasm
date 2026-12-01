#!/usr/bin/env python3
"""Compare the original and expanded selection in the same compiler."""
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
        if source.count(old) != 1:
            raise ValueError(f'expected one occurrence of {old!r}, found {source.count(old)}')
        source = source.replace(old, new, 1)

    update("p.add_argument('--compare-replay', action='store_true')",
           """p.add_argument('--compare-replay', action='store_true')
p.add_argument('--compare-scratch', type=Path)""")
    update("""        replay = 'install' if name.endswith('-replay') else args.reverse_replay""",
           """        scratch = name.endswith('-scratch')
        name = name.removesuffix('-scratch')
        replay = 'install' if name.endswith('-replay') else args.reverse_replay""")
    update("""            if args.batch_select:
                e['GOOSE_NATIVE_BATCH_SELECT'] = str(args.batch_select.resolve())""",
           """            selection = args.compare_scratch if scratch or (args.compare_scratch and not replay) else args.batch_select
            if selection:
                e['GOOSE_NATIVE_BATCH_SELECT'] = str(selection.resolve())""")
    update("""    if args.compare_merge:
        assert args.compare_replay and not args.replay_merge
        modes.extend(f'install-replay+{variant}' for variant in args.compare_merge)
    for index""",
           """    if args.compare_merge:
        assert args.compare_replay and not args.replay_merge
        modes.extend(f'install-replay+{variant}' for variant in args.compare_merge)
    if args.compare_scratch:
        assert args.batch_select and args.compare_replay and not args.compare_merge
        modes.append('install-replay-scratch')
    for index""")
    args.output.write_text(source)


if __name__ == '__main__':
    main()
