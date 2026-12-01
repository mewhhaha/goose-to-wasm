#!/usr/bin/env python3
"""Enable and compare explicit namespace-token relocation."""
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


replace("args = p.parse_args()", """p.add_argument('--prefix-namespace', action='store_true')
p.add_argument('--compare-prefix-namespace', action='store_true')
args = p.parse_args()
if args.prefix_namespace or args.compare_prefix_namespace:
    assert args.prefix_changed_fields
if args.compare_prefix_namespace:
    assert args.compare_extra_launch is not None and not args.prefix_namespace""")
replace(
    "        project_rows = args.project_rows or name.endswith('-project-rows')",
    """        prefix_namespace = args.prefix_namespace or name.endswith('-prefix-namespace')
        name = name.removesuffix('-prefix-namespace')
        project_rows = args.project_rows or name.endswith('-project-rows')""",
)
replace(
    """                        if args.prefix_changed_fields:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_PREFIX_FIELDS'] = '1'""",
    """                        if args.prefix_changed_fields:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_PREFIX_FIELDS'] = '1'
                        if prefix_namespace:
                            e['GOOSE_NATIVE_ALLOC_SCOPE_NAMESPACE'] = '1'""",
)
replace(
    "        modes.append('install-extra-build')",
    """        modes.append('install-extra-build')
        if args.compare_prefix_namespace:
            modes.append('install-extra-build-prefix-namespace')""",
)
args.output.write_text(source)
