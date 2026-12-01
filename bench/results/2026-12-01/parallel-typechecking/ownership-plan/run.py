#!/usr/bin/env python3
"""Exercise the ID planner and verify it ran before the ordered check."""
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
    """p.add_argument('--plan-allocation', action='store_true')
p.add_argument('--reuse-checked-nodes', action='store_true')
p.add_argument('--reuse-referenced-rows', action='store_true')
p.add_argument('--reuse-private-scopes', action='store_true')
p.add_argument('--indexed-row-reads', action='store_true')
p.add_argument('--compare-indexed-row-reads', action='store_true')
args = p.parse_args()
if args.plan_allocation:
    assert args.share_audit and args.audit_append_ids
if args.compare_indexed_row_reads:
    assert args.compare_extra_launch is not None and args.plan_allocation""",
)
replace(
    """                        if args.audit_append_ids:
                            e['GOOSE_NATIVE_BUILD_COMPARE_APPENDS'] = '1'""",
    """                        if args.audit_append_ids:
                            e['GOOSE_NATIVE_BUILD_COMPARE_APPENDS'] = '1'
                        if args.plan_allocation:
                            e['GOOSE_NATIVE_BUILD_OWNERSHIP'] = '1'
                        if args.reuse_checked_nodes:
                            e['GOOSE_NATIVE_ALLOC_REUSE'] = '1'
                        if args.reuse_referenced_rows:
                            e['GOOSE_NATIVE_ALLOC_REUSE_REFERENCES'] = '1'
                        if args.reuse_private_scopes:
                            e['GOOSE_NATIVE_ALLOC_REUSE_SCOPES'] = '1'""",
)
replace(
    """                    if args.share_audit and regular == 'install':
                        build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_SHARED_READ ') for line in lines)""",
    """                    if args.share_audit and regular == 'install':
                        build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_SHARED_READ ') for line in lines)
                    if args.plan_allocation and regular == 'install':
                        planned = next((i for i, line in enumerate(lines) if line.startswith(b'LIVE_BUILD_ALLOC_TIME 1 ')), -1)
                        checked = next((i for i, line in enumerate(lines) if line.startswith(b'LIVE_BUILD_ORDERED ')), -1)
                        audited = any(line.startswith(b'LIVE_BUILD_ALLOC_PROOF 0 ') for line in lines)
                        build_ok = build_ok and audited and 0 <= planned < checked""",
)
replace(
    """        extra_launch = name.endswith('-extra-build')""",
    """        indexed_rows = args.indexed_row_reads or name.endswith('-indexed-rows')
        name = name.removesuffix('-indexed-rows')
        extra_launch = name.endswith('-extra-build')""",
)
replace(
    """                            e['GOOSE_NATIVE_ALLOC_REUSE_SCOPES'] = '1'""",
    """                            e['GOOSE_NATIVE_ALLOC_REUSE_SCOPES'] = '1'
                        if indexed_rows:
                            e['GOOSE_NATIVE_ALLOC_INDEXED_ROWS'] = '1'""",
)
replace(
    """        modes.append('install-extra-build')""",
    """        modes.append('install-extra-build')
        if args.compare_indexed_row_reads:
            modes.append('install-extra-build-indexed-rows')""",
)
args.output.write_text(source)
