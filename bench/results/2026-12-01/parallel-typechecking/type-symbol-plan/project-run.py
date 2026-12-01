#!/usr/bin/env python3
"""Run the staged payload audit as an alternative to the ID-only arm."""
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


replace("args = p.parse_args()", """p.add_argument('--project-rows', action='store_true')
p.add_argument('--compare-project-rows', action='store_true')
args = p.parse_args()
if args.project_rows or args.compare_project_rows:
    assert args.intern_type_symbols and args.indexed_row_reads and args.plan_allocation
if args.compare_project_rows:
    assert args.compare_extra_launch is not None and not args.project_rows""")
replace(
    "        indexed_rows = args.indexed_row_reads or name.endswith('-indexed-rows')",
    """        project_rows = args.project_rows or name.endswith('-project-rows')
        name = name.removesuffix('-project-rows')
        indexed_rows = args.indexed_row_reads or name.endswith('-indexed-rows')""",
)
replace(
    """                        if args.intern_type_symbols:
                            e['GOOSE_NATIVE_ALLOC_INTERN_ROWS'] = '1'""",
    """                        if args.intern_type_symbols:
                            e['GOOSE_NATIVE_ALLOC_INTERN_ROWS'] = '1'
                        if project_rows:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_ROWS'] = '1'""",
)
replace(
    """                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_ALLOC_INTERNS ') for line in lines)""",
    """                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_ALLOC_INTERNS ') for line in lines)
                        if project_rows:
                            projections = [line.split()[1] for line in lines
                                           if line.startswith(b'LIVE_BUILD_PROJECT_COMPARE ')]
                            build_ok = build_ok and projections == [b'0', b'1', b'2']""",
)
replace(
    "        modes.append('install-extra-build')",
    """        modes.append('install-extra-build')
        if args.compare_project_rows:
            modes.append('install-extra-build-project-rows')""",
)
args.output.write_text(source)
