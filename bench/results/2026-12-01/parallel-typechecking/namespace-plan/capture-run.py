#!/usr/bin/env python3
"""Compare packet packing with the reused baseline reads enabled."""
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


replace("args = p.parse_args()", """p.add_argument('--retain-node-base', action='store_true')
p.add_argument('--compare-retain-node-base', action='store_true')
p.add_argument('--all-append-domains', action='store_true')
args = p.parse_args()
if args.retain_node_base or args.compare_retain_node_base:
    assert args.project_prefix
if args.compare_retain_node_base:
    assert args.compare_extra_launch is not None and not args.retain_node_base
if args.all_append_domains:
    assert args.plan_allocation""")
replace(
    "        post_audit = not name.endswith('-no-post-audit')",
    """        retain_node_base = args.retain_node_base or name.endswith('-retain-node-base')
        name = name.removesuffix('-retain-node-base')
        post_audit = not name.endswith('-no-post-audit')""",
)
replace(
    """                        if not post_audit:
                            e['GOOSE_NATIVE_ALLOC_TIMING_NO_AUDIT'] = '1'""",
    """                        if not post_audit:
                            e['GOOSE_NATIVE_ALLOC_TIMING_NO_AUDIT'] = '1'
                        if retain_node_base:
                            e['GOOSE_NATIVE_ALLOC_RETAIN_NODE_BASE'] = '1'
                        if args.all_append_domains:
                            e['GOOSE_NATIVE_ALLOC_ALL_DOMAINS'] = '1'""",
)
replace(
    """                        if args.project_prefix:
                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_NODE_MERGE_STAGE ') for line in lines)""",
    """                        if args.project_prefix:
                            base_marker = f'LIVE_BUILD_NODE_BASE {int(retain_node_base)} '.encode()
                            build_ok = build_ok and any(line.startswith(base_marker) for line in lines)
                            build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_NODE_MERGE_STAGE ') for line in lines)""",
)
replace(
    "        modes.append('install-extra-build')",
    """        modes.append('install-extra-build')
        if args.compare_retain_node_base:
            modes.append('install-extra-build-retain-node-base')""",
)
args.output.write_text(source)
