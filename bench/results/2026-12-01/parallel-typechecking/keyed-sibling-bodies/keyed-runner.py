#!/usr/bin/env python3
"""Add the keyed sibling receipts to the matched Blot2 runner."""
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

    update("p.add_argument('--compare-scratch', type=Path)", """p.add_argument('--compare-scratch', type=Path)
p.add_argument('--sibling-body-tokens')
p.add_argument('--sibling-body-mode', choices=('stage', 'install'), default='stage')
p.add_argument('--compare-sibling-bodies', action='store_true')""")
    update("""        scratch = name.endswith('-scratch')
        name = name.removesuffix('-scratch')""",
           """        keyed = name.endswith('-keyed')
        name = name.removesuffix('-keyed')
        scratch = name.endswith('-scratch')
        name = name.removesuffix('-scratch')""")
    update("""                e['GOOSE_LEASE_EXCHANGE'] = 'ready:' + ','.join(map(str, tokens))""",
           """                e['GOOSE_LEASE_EXCHANGE'] = 'ready:' + ','.join(map(str, tokens))
                if args.sibling_body_tokens and (not args.compare_sibling_bodies or keyed):
                    e['GOOSE_NATIVE_SIBLING_BODIES'] = args.sibling_body_tokens
                    e['GOOSE_NATIVE_SIBLING_BODY_MODE'] = args.sibling_body_mode""")
    update("""    if args.compare_scratch:
        assert args.batch_select and args.compare_replay and not args.compare_merge
        modes.append('install-replay-scratch')
    for index""",
           """    if args.compare_scratch:
        assert args.batch_select and args.compare_replay and not args.compare_merge
        modes.append('install-replay-scratch')
    if args.compare_sibling_bodies:
        assert args.compare_scratch and args.sibling_peers and args.sibling_body_tokens
        modes = ['ordinary', 'install-replay-scratch', 'install-replay-scratch-keyed']
    for index""")

    args.output.write_text(source)


if __name__ == '__main__':
    main()
