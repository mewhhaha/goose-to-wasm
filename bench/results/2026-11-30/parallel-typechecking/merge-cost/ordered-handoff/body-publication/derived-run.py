#!/usr/bin/env python3
"""Compare packet compaction with ordinary publication on the same executable."""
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
    """p.add_argument('--body-publication', action='store_true')
p.add_argument('--compare-body-publication', action='store_true')
args = p.parse_args()
assert not (args.body_publication or args.compare_body_publication) or args.dual""",
)
replace(
    """        snapshot = None
        snapshot_hybrid""",
    """        body_publication = args.body_publication or name.endswith('-body')
        name = name.removesuffix('-body')
        snapshot = None
        snapshot_hybrid""",
)
replace(
    """            if args.direct_first:""",
    """            if body_publication:
                e['GOOSE_NATIVE_BODY_PUBLICATION'] = '1'
            if args.direct_first:""",
)
replace(
    """        if args.direct_first and regular != 'ordinary':""",
    """        if body_publication and regular != 'ordinary' and not args.expect_sparse_reject:
            replica_ok = replica_ok and sum(line.startswith(b'LIVE_BODY_PUBLICATION') for line in lines) == 2
        if args.direct_first and regular != 'ordinary':""",
)
replace(
    """    modes = ['ordinary', 'install']""",
    """    modes = ['ordinary', 'install']
    if args.compare_body_publication:
        modes.append('install-body')""",
)
replace(
    """        run('audit-second', 8, 'wasm', -1)
        if args.compare_dual_snapshots:""",
    """        run('audit-second', 8, 'wasm', -1)
        if args.compare_body_publication:
            run('trial-body', 8, 'wasm', -1)
            run('audit-second-body', 8, 'wasm', -1)
        if args.compare_dual_snapshots:""",
)
args.output.write_text(source)
