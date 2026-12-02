#!/usr/bin/env python3
"""Rotate copy policies inside the same four-body checker experiment."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


needle = "p.add_argument('--compare-node-image', choices=('all', 'touch', 'retain', 'huge'))"
replace(needle, needle + """
p.add_argument('--snapshot-study', choices=('stores', 'lanes', 'images', 'sparse', 'start', 'cold'))
p.add_argument('--snapshot-candidate', default='stream-both')
p.add_argument('--snapshot-reserve-mib', type=int, default=64)
p.add_argument('--snapshot-hint', type=Path)
p.add_argument('--snapshot-reverse', action='store_true')
""")
replace("        arm = mode\n        ahead = ", """        arm = mode
        mode, _, copy_policy = mode.partition('-copy-')
        ahead = """)
replace("        e = env.copy()\n        if args.compare_join_ahead:", """        e = env.copy()
        if args.snapshot_study:
            e.pop('GOOSE_SNAPSHOT_STREAM_STORES', None)
            e.pop('GOOSE_SNAPSHOT_COPY_LANES', None)
            e.pop('GOOSE_FIRST_SNAPSHOT_IMAGE_MIB', None)
            e.pop('GOOSE_FIRST_SNAPSHOT_IMAGE_HINT', None)
            e.pop('GOOSE_FIRST_SNAPSHOT_IMAGE_AFTER_PARSE', None)
            if copy_policy == 'delayed-image':
                e['GOOSE_FIRST_SNAPSHOT_IMAGE_AFTER_PARSE'] = '1'
                copy_policy = 'stream-image'
            if copy_policy == 'sparse-image':
                assert args.snapshot_hint
                e['GOOSE_FIRST_SNAPSHOT_IMAGE_HINT'] = str(args.snapshot_hint.resolve())
                copy_policy = 'stream-image'
            if copy_policy in ('image', 'stream-image', 'later-image'):
                e['GOOSE_FIRST_SNAPSHOT_IMAGE_MIB'] = str(args.snapshot_reserve_mib)
                copy_policy = {'image': '', 'stream-image': 'stream-both',
                               'later-image': 'stream-later'}[copy_policy]
            if copy_policy.startswith('stream-'):
                side = copy_policy.removeprefix('stream-')
                if side.isdigit():
                    e['GOOSE_SNAPSHOT_COPY_LANES'] = side
                    side = 'both'
                assert side in ('first', 'later', 'both'), side
                e['GOOSE_SNAPSHOT_STREAM_STORES'] = side
            elif copy_policy.startswith('cached-'):
                e['GOOSE_SNAPSHOT_COPY_LANES'] = copy_policy.removeprefix('cached-')
            else:
                assert copy_policy in ('', 'control'), copy_policy
        if args.compare_join_ahead:""")
replace("        preparation = preparations.get(arm, args.pair_image)",
        "        preparation = preparations.get(arm.partition('-copy-')[0], args.pair_image)")
replace("    for index in range(args.rounds if args.only is None else 0):", """    if args.snapshot_study:
        assert args.compare_node_image == 'huge' and args.no_proof and args.only is None
        base = 'install-explain-prefix-private-huge'
        if args.snapshot_study == 'stores':
            policies = ('stream-first', 'stream-later', 'stream-both')
        elif args.snapshot_study == 'lanes':
            policies = ('cached-2', 'cached-4', 'stream-2', 'stream-4', 'stream-both')
        elif args.snapshot_study == 'images':
            policies = ('image', 'stream-later', 'later-image', 'stream-image')
        elif args.snapshot_study == 'sparse':
            policies = ('stream-later', 'stream-image', 'sparse-image')
        elif args.snapshot_study == 'start':
            policies = ('stream-later', 'stream-image', 'delayed-image')
        else:
            policies = (args.snapshot_candidate,)
        modes = ['ordinary', base, 'ordinary-copy-control', *(f'{base}-copy-{p}' for p in policies)]
        if args.snapshot_reverse:
            modes.reverse()
    for index in range(args.rounds if args.only is None else 0):""")
args.output.write_text(source)
