#!/usr/bin/env python3
"""Compare in-place and copied staging with the same worker packet."""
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


replace("args = p.parse_args()", """p.add_argument('--stage-inplace', action='store_true')
p.add_argument('--compare-stage-inplace', action='store_true')
args = p.parse_args()
if args.stage_inplace or args.compare_stage_inplace:
    assert args.project_rows
if args.compare_stage_inplace:
    assert args.compare_extra_launch is not None and not args.stage_inplace""")
replace(
    "        prefix_namespace = args.prefix_namespace or name.endswith('-prefix-namespace')",
    """        stage_inplace = args.stage_inplace or name.endswith('-stage-inplace')
        name = name.removesuffix('-stage-inplace')
        prefix_namespace = args.prefix_namespace or name.endswith('-prefix-namespace')""",
)
replace(
    """                        if args.project_text:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_TEXT'] = '1'""",
    """                        if args.project_text:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_TEXT'] = '1'
                        if stage_inplace:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_INPLACE'] = '1'""",
)
replace(
    "        modes.append('install-extra-build')",
    """        modes.append('install-extra-build')
        if args.compare_stage_inplace:
            modes.append('install-extra-build-stage-inplace')""",
)
args.output.write_text(source)
