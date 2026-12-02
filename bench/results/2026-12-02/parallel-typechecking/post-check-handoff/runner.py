#!/usr/bin/env python3
"""Extend the delayed-image runner with matched handoff page-promotion arms."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def insert(anchor, extra):
    global source
    assert source.count(anchor) == 1, anchor
    source = source.replace(anchor, anchor + extra)


insert("p.add_argument('--snapshot-candidate', default='stream-both')",
       "\np.add_argument('--promote-handoff', action='store_true')"
       "\np.add_argument('--scratch-handoff', choices=('reset', 'fresh'))")
insert("        if args.snapshot_study:\n            e.pop('GOOSE_SNAPSHOT_STREAM_STORES', None)", """
            if args.promote_handoff:
                e.pop('GOOSE_POSTCHECK_PROMOTE', None)
                copy_policy, _, promotion = copy_policy.partition('-promote-')
                if promotion:
                    e['GOOSE_POSTCHECK_PROMOTE'] = promotion
            if args.scratch_handoff:
                e.pop('GOOSE_POSTCHECK_SCRATCH_RESET', None)
                e.pop('GOOSE_POSTCHECK_SCRATCH_FRESH', None)
                if copy_policy == f'delayed-image-{args.scratch_handoff}-scratch':
                    copy_policy = 'delayed-image'
                    e[f'GOOSE_POSTCHECK_SCRATCH_{args.scratch_handoff.upper()}'] = '1'""")
insert("            policies = (args.snapshot_candidate,)", """
        if args.promote_handoff:
            assert args.snapshot_candidate == 'delayed-image' and args.snapshot_study == 'cold'
            policies += ('delayed-image-promote-extras', 'delayed-image-promote-inputs')""")
anchor = "        if args.snapshot_reverse:\n            modes.reverse()"
assert source.count(anchor) == 1
source = source.replace(anchor, """        if args.scratch_handoff:
            assert args.snapshot_candidate == 'delayed-image' and args.snapshot_study == 'cold'
            modes = ['ordinary', 'ordinary-copy-control', f'{base}-copy-delayed-image',
                     f'{base}-copy-delayed-image-{args.scratch_handoff}-scratch']
""" + anchor)
args.output.write_text(source)
