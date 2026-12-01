#!/usr/bin/env python3
"""Run the inherited-node patch audit with field-level relocation."""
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


replace("args = p.parse_args()", """p.add_argument('--prefix-changed-fields', action='store_true')
args = p.parse_args()
if args.prefix_changed_fields:
    assert args.project_prefix""")
replace(
    """                        if args.project_prefix:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_PREFIX'] = '1'""",
    """                        if args.project_prefix:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_PREFIX'] = '1'
                        if args.prefix_changed_fields:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_PREFIX_FIELDS'] = '1'""",
)
args.output.write_text(source)
