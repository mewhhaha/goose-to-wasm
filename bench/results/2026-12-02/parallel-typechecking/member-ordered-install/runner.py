#!/usr/bin/env python3
"""Rotate observer, install, and ordinary arms on one compiler executable."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def substitute(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


substitute("p.add_argument('--compare-member-cuts', action='store_true')",
           "p.add_argument('--compare-member-cuts', action='store_true')\n"
           "p.add_argument('--member-install-study', choices=('phase', 'cold'))\n"
           "p.add_argument('--member-raw-plan', type=Path)\n"
           "p.add_argument('--member-packed-plan', type=Path)")
substitute("args = p.parse_args()", """args = p.parse_args()
if args.member_install_study:
    assert not args.only and args.no_proof and args.member_dense
    assert args.member_packed_plan.is_file()
    assert args.member_install_study != 'phase' or args.member_raw_plan.is_file()
""")
substitute("        arm = mode\n", "        arm = mode\n        if arm.startswith('member-'): mode = 'install'\n")
substitute("        if args.compare_member_cuts:\n", """        if args.member_install_study:
            e = {k: v for k, v in e.items() if not k.startswith('GOOSE_FIRST_MEMBER_')}
            if arm.startswith('member-'):
                e.update(GOOSE_FIRST_MEMBER_RETURN='headers', GOOSE_FIRST_MEMBER_BROKER='50',
                         GOOSE_FIRST_MEMBER_BROKER_LIMIT='16', GOOSE_FIRST_MEMBER_BROKER_ACTIVE='1',
                         GOOSE_FIRST_MEMBER_BROKER_EARLY_ACTIVE='1')
                plan = args.member_raw_plan if arm == 'member-raw' else args.member_packed_plan
                e['GOOSE_FIRST_MEMBER_TRANSFER_PLAN'] = str(plan.resolve())
                if arm in ('member-observe', 'member-fused'):
                    e['GOOSE_FIRST_MEMBER_TRANSFER_FUSED'] = '1'
                if arm != 'member-observe':
                    e.update(GOOSE_FIRST_MEMBER_TRANSFER_INSTALL='1', GOOSE_FIRST_MEMBER_TRANSFER_WAIT='10')
        if args.compare_member_cuts:
""")
substitute("    for index in range(args.rounds if args.only is None else 0):",
           """    if args.member_install_study:
        modes = ['ordinary', 'install', 'member-observe', 'member-fused']
        if args.member_install_study == 'phase':
            modes[3:3] = ['member-raw', 'member-packed']
    for index in range(args.rounds if args.only is None else 0):""")
args.output.write_text(source)
