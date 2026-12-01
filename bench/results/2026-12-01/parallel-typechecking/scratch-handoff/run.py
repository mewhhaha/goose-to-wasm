#!/usr/bin/env python3
"""Measure scratch trimming in the early and actually installed body paths."""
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


replace("args = p.parse_args()", """p.add_argument('--trim-body-work', choices=('integer', 'both'))
p.add_argument('--compare-trim-body-work', choices=('integer', 'both'))
args = p.parse_args()
if args.trim_body_work or args.compare_trim_body_work:
    assert args.build_capture in ('descendant', 'ordered-tails')
if args.compare_trim_body_work:
    assert not args.trim_body_work and (args.build_capture != 'descendant' or args.compare_extra_launch is not None)""")
replace(
    "        retain_node_base = args.retain_node_base or name.endswith('-retain-node-base')",
    """        trim_body_work = args.compare_trim_body_work if name.endswith('-trim-work') else args.trim_body_work
        name = name.removesuffix('-trim-work')
        retain_node_base = args.retain_node_base or name.endswith('-retain-node-base')""",
)
replace(
    """            e['GOOSE_DELTA_PROFILE_TABLES'] = '1'""",
    """            e['GOOSE_DELTA_PROFILE_TABLES'] = '1'
            if trim_body_work:
                e['GOOSE_NATIVE_ALLOC_TRIM_WORK'] = trim_body_work""",
)
replace(
    """        success = (build_ok and replica_ok and shadow_ok and proc.returncode == 0""",
    """        if trim_body_work and build_capture and regular != 'ordinary':
            trimmed = {line.split()[1] for line in lines if line.startswith(b'LIVE_BUILD_TRIM_WORK ')}
            build_ok = build_ok and (trimmed == ({b'P', b'W'} if build_capture == 'descendant' else {b'L'}))
        success = (build_ok and replica_ok and shadow_ok and proc.returncode == 0""",
)
replace(
    "    modes = ['ordinary', 'install']",
    """    modes = ['ordinary', 'install']
    if args.compare_trim_body_work and args.build_capture == 'ordered-tails':
        modes.append('install-trim-work')""",
)
replace(
    "        modes.append('install-extra-build')",
    """        modes.append('install-extra-build')
        if args.compare_trim_body_work and args.build_capture == 'descendant':
            modes.append('install-extra-build-trim-work')""",
)
args.output.write_text(source)
