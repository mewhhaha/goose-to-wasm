#!/usr/bin/env python3
"""Exercise the third worker's text and token suffix projection."""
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


replace("args = p.parse_args()", """p.add_argument('--project-text', action='store_true')
args = p.parse_args()
if args.project_text:
    assert args.plan_allocation and args.indexed_row_reads""")
replace(
    """                        if prefix_namespace:
                            e['GOOSE_NATIVE_ALLOC_SCOPE_NAMESPACE'] = '1'""",
    """                        if prefix_namespace:
                            e['GOOSE_NATIVE_ALLOC_SCOPE_NAMESPACE'] = '1'
                        if args.project_text:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_TEXT'] = '1'""",
)
args.output.write_text(source)
