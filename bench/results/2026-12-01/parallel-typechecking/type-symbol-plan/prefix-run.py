#!/usr/bin/env python3
"""Collect the field-level inherited-node merge audit."""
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


replace("args = p.parse_args()", """p.add_argument('--project-prefix', action='store_true')
args = p.parse_args()
if args.project_prefix:
    assert args.project_rows""")
replace(
    """                        if project_rows:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_ROWS'] = '1'""",
    """                        if project_rows:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_ROWS'] = '1'
                        if args.project_prefix:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_PREFIX'] = '1'""",
)
replace(
    """                            build_ok = build_ok and projections == [b'0', b'1', b'2']""",
    """                            build_ok = build_ok and projections == [b'0', b'1', b'2']
                        if args.project_prefix:
                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_NODE_MERGE_STAGE ') for line in lines)
                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_NODE_MERGE_COMPARE ') for line in lines)""",
)
args.output.write_text(source)
