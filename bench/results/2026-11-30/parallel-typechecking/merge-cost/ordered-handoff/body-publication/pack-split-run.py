#!/usr/bin/env python3
"""Measure concurrent packet encoders against the same ordered checker."""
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
    """p.add_argument('--pack-split', action='store_true')
p.add_argument('--compare-pack-split', action='store_true')
args = p.parse_args()
assert not (args.pack_split or args.compare_pack_split) or args.dual""",
)
replace(
    """        body_publication = args.body_publication""",
    """        pack_split = args.pack_split or name.endswith('-pack')
        name = name.removesuffix('-pack')
        body_publication = args.body_publication""",
)
replace(
    """            if body_publication:""",
    """            if pack_split:
                e['GOOSE_NATIVE_PACK_SPLIT'] = '1'
            if body_publication:""",
)
replace(
    """        if body_publication and regular != 'ordinary'""",
    """        if pack_split and regular != 'ordinary' and not args.expect_sparse_reject:
            markers = sum(line.startswith(b'LIVE_WORKER_PACK_SPLIT ') for line in lines)
            replica_ok = replica_ok and markers == (2 if jobs > 1 else 0)
        if body_publication and regular != 'ordinary'""",
)
replace(
    """    if args.compare_body_publication:
        modes.append('install-body')""",
    """    if args.compare_body_publication:
        modes.append('install-body')
    if args.compare_pack_split:
        modes.append('install-pack')""",
)
replace(
    """        if args.compare_body_publication:
            run('trial-body', 8, 'wasm', -1)
            run('audit-second-body', 8, 'wasm', -1)""",
    """        if args.compare_body_publication:
            run('trial-body', 8, 'wasm', -1)
            run('audit-second-body', 8, 'wasm', -1)
        if args.compare_pack_split:
            run('trial-pack', 8, 'wasm', -1)
            run('audit-second-pack', 8, 'wasm', -1)""",
)
args.output.write_text(source)
