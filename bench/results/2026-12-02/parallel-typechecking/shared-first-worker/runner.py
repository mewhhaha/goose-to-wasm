#!/usr/bin/env python3
"""Compare optional observers below the existing compile worker."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


replace(
    "p.add_argument('--compare-node-image', choices=('all', 'touch', 'retain', 'huge'))",
    """p.add_argument('--compare-node-image', choices=('all', 'touch', 'retain', 'huge'))
p.add_argument('--member-dense', action='store_true')
p.add_argument('--member-mirror', type=Path)
p.add_argument('--compare-member-mirror', action='store_true')
p.add_argument('--compare-member-observers', action='store_true')""",
)
replace(
    """                 'install-explain-prefix-private-huge': 'prefix'}.get(mode)""",
    """                 'install-explain-prefix-private-huge': 'prefix',
                 'install-explain-prefix-private-huge-member-direct': 'prefix',
                 'install-explain-prefix-private-huge-member-annotation': 'prefix',
                 'install-explain-prefix-private-huge-member-headers': 'prefix',
                 'install-explain-prefix-private-huge-member-leaves': 'prefix'}.get(mode)""",
)
replace(
    """        e = env.copy()
        if args.compare_join_ahead:""",
    """        e = env.copy()
        if args.member_dense:
            for option in ('DUAL_SNAPSHOT_PLAN', 'WORKER_HYBRID', 'LAUNCH_MIRROR',
                           'LAUNCH_MIRROR_PAGES', 'SHARD_MIRROR_COPY', 'LAUNCH_MIRROR_GUARDS'):
                e.pop('GOOSE_FIRST_NATIVE_' + option, None)
        if args.member_mirror:
            assert not args.member_dense
            if not args.compare_member_mirror or '-member-' in arm:
                e['GOOSE_FIRST_NATIVE_DUAL_SNAPSHOT_PLAN'] = str(args.member_mirror.resolve())
        if args.compare_member_observers or args.compare_member_mirror:
            e.pop('GOOSE_FIRST_MEMBER_PROBE', None)
            if '-member-' in arm:
                e['GOOSE_FIRST_MEMBER_PROBE'] = arm.split('-member-', 1)[1]
        if args.compare_join_ahead:""",
)
replace(
    """        preparation = preparations.get(arm, args.pair_image)""",
    """        preparation = 'huge' if '-huge-member-' in arm else preparations.get(arm, args.pair_image)""",
)
replace(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_member_observers:
        assert args.compare_node_image == 'huge'
        private = 'install-explain-prefix-private-huge'
        modes = [private, *(f'{private}-member-{mode}'
                            for mode in ('direct', 'annotation', 'headers', 'leaves'))]
    if args.compare_member_mirror:
        assert args.compare_node_image == 'huge' and args.member_mirror
        assert not args.member_dense and not args.compare_member_observers
        private = 'install-explain-prefix-private-huge'
        modes = [private, f'{private}-member-direct']
    for index in range(args.rounds if args.only is None else 0):""",
)
args.output.write_text(source)
