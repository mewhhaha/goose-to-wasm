#!/usr/bin/env python3
"""Exercise the extra inherited receipts and require a clean third worker."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    "args = p.parse_args()",
    """p.add_argument('--extra-inherited', action='store_true')
p.add_argument('--compare-extra-launch', type=int)
p.add_argument('--share-audit', action='store_true')
p.add_argument('--compare-inherited-nodes', action='store_true')
p.add_argument('--audit-append-ids', action='store_true')
args = p.parse_args()""",
)
replace(
    """        resumed = name.endswith('-resume-build')
        launch_call = args.compare_inherited_launch if resumed else args.build_launch_call""",
    """        extra_launch = name.endswith('-extra-build')
        name = name.removesuffix('-extra-build')
        resumed = name.endswith('-resume-build') or extra_launch
        launch_call = args.compare_inherited_launch if resumed else args.build_launch_call
        if extra_launch:
            launch_call = args.compare_extra_launch""",
)
replace(
    """                    if args.return_root_receipt or resumed:
                        e['GOOSE_NATIVE_RETURN_ROOT_RECEIPT'] = '1'""",
    """                    if args.return_root_receipt or resumed:
                        e['GOOSE_NATIVE_RETURN_ROOT_RECEIPT'] = '1'
                    if args.extra_inherited or extra_launch:
                        e['GOOSE_NATIVE_EXTRA_INHERITED'] = '1'
                    if args.share_audit:
                        e['GOOSE_NATIVE_BUILD_SHARE'] = '1'
                        if args.compare_inherited_nodes:
                            e['GOOSE_NATIVE_BUILD_COMPARE_NODES'] = '1'
                        if args.audit_append_ids:
                            e['GOOSE_NATIVE_BUILD_COMPARE_APPENDS'] = '1'""",
)
replace(
    """                    if resumed:
                        build_ok = build_ok and any(line.startswith(b'LIVE_INHERITED_RECEIPT 1 ')
                                                     for line in lines)""",
    """                    if resumed:
                        applied = [int(line.split()[-1]) for line in lines
                                   if line.startswith(b'LIVE_INHERITED_RECEIPT 1 ')]
                        expected_peers = {1341655, 446287, 441229} if extra_launch else {1341655}
                        build_ok = build_ok and set(applied) == expected_peers and len(applied) == len(expected_peers)
                        build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_BODY_PACKET ') for line in lines)
                        build_ok = build_ok and not any(line.startswith(b'LIVE_BUILD_DESC_DIAGNOSTIC ')
                                                        for line in lines)
                    if args.share_audit and regular == 'install':
                        build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_SHARED_READ ') for line in lines)""",
)
replace(
    """    if args.compare_inherited_launch is not None:
        modes.append('install-resume-build')""",
    """    if args.compare_inherited_launch is not None:
        modes.append('install-resume-build')
    if args.compare_extra_launch is not None:
        modes.append('install-extra-build')""",
)
args.output.write_text(source)
