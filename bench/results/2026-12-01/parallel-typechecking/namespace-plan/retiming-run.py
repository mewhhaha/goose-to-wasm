#!/usr/bin/env python3
"""Compare preparation timing with and without the post-check audit."""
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


replace("args = p.parse_args()", """p.add_argument('--compare-no-post-audit', action='store_true')
args = p.parse_args()
if args.compare_no_post_audit:
    assert args.no_proof and args.plan_allocation and args.compare_extra_launch is not None""")
replace(
    "        stage_inplace = args.stage_inplace or name.endswith('-stage-inplace')",
    """        post_audit = not name.endswith('-no-post-audit')
        name = name.removesuffix('-no-post-audit')
        stage_inplace = args.stage_inplace or name.endswith('-stage-inplace')""",
)
replace(
    """                        if stage_inplace:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_INPLACE'] = '1'""",
    """                        if stage_inplace:
                            e['GOOSE_NATIVE_ALLOC_PROJECT_INPLACE'] = '1'
                        if not post_audit:
                            e['GOOSE_NATIVE_ALLOC_TIMING_NO_AUDIT'] = '1'""",
)
replace(
    """                        build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_SHARED_READ ') for line in lines)""",
    """                        marker = b'LIVE_BUILD_SHARED_READ ' if post_audit else b'LIVE_BUILD_POST_CHECK 0 '
                        build_ok = build_ok and any(line.startswith(marker) for line in lines)""",
)
replace("build_ok = build_ok and audited and 0 <= planned < checked",
        "build_ok = build_ok and audited == post_audit and 0 <= planned < checked")
replace(
    """                        if project_rows:
                            projections = [line.split()[1] for line in lines
                                           if line.startswith(b'LIVE_BUILD_PROJECT_COMPARE ')]""",
    """                        if project_rows:
                            marker = b'LIVE_BUILD_PROJECT_COMPARE ' if post_audit else b'LIVE_BUILD_PROJECT_STAGE '
                            projections = [line.split()[1] for line in lines if line.startswith(marker)]""",
)
replace(
    """                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_NODE_MERGE_COMPARE ') for line in lines)""",
    """                            if post_audit:
                                build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_NODE_MERGE_COMPARE ') for line in lines)""",
)
replace(
    "        modes.append('install-extra-build')",
    """        modes.append('install-extra-build')
        if args.compare_no_post_audit:
            modes.append('install-extra-build-no-post-audit')""",
)
args.output.write_text(source)
