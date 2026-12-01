#!/usr/bin/env python3
"""Exercise the type and symbol relocations in the frozen body planner."""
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


replace("args = p.parse_args()", """p.add_argument('--intern-type-symbols', action='store_true')
args = p.parse_args()""")
replace(
    """                        if indexed_rows:
                            e['GOOSE_NATIVE_ALLOC_INDEXED_ROWS'] = '1'""",
    """                        if indexed_rows:
                            e['GOOSE_NATIVE_ALLOC_INDEXED_ROWS'] = '1'
                        if args.intern_type_symbols:
                            e['GOOSE_NATIVE_ALLOC_INTERN_ROWS'] = '1'""",
)
replace(
    """                        build_ok = build_ok and audited and 0 <= planned < checked""",
    """                        build_ok = build_ok and audited and 0 <= planned < checked
                        if args.intern_type_symbols:
                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_ALLOC_INTERNS ') for line in lines)""",
)
args.output.write_text(source)
