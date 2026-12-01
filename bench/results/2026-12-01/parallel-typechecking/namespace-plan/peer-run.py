#!/usr/bin/env python3
"""Validate receipt admission and the bounded wait on a delayed Blot2 peer."""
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


replace("args = p.parse_args()", """p.add_argument('--require-build-peers', action='store_true')
p.add_argument('--peer-wait-us', type=int, default=0)
p.add_argument('--test-peer-delay-us', type=int, default=0)
p.add_argument('--expect-peer-reject', action='store_true')
args = p.parse_args()
if args.require_build_peers or args.peer_wait_us or args.test_peer_delay_us:
    assert args.plan_allocation
if args.expect_peer_reject:
    assert args.require_build_peers and args.test_peer_delay_us and args.only == 'install'""")
replace(
    """                        if args.all_append_domains:
                            e['GOOSE_NATIVE_ALLOC_ALL_DOMAINS'] = '1'""",
    """                        if args.all_append_domains:
                            e['GOOSE_NATIVE_ALLOC_ALL_DOMAINS'] = '1'
                        if args.require_build_peers:
                            e['GOOSE_NATIVE_ALLOC_REQUIRE_PEERS'] = '1'
                        if args.peer_wait_us:
                            e['GOOSE_NATIVE_ALLOC_PEER_WAIT_US'] = str(args.peer_wait_us)
                        if args.test_peer_delay_us:
                            e['GOOSE_NATIVE_ALLOC_TEST_PEER_DELAY_US'] = str(args.test_peer_delay_us)""",
)
replace(
    """                    if args.plan_allocation and regular == 'install':
                        planned = next""",
    """                    if args.test_peer_delay_us and regular == 'install':
                        build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_PEER_TEST_LATE ') for line in lines)
                    if args.expect_peer_reject and regular == 'install':
                        build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_PEER_PLAN_REJECT 1134708 ') for line in lines)
                        build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_ALLOC_TIME 0 ') for line in lines)
                    elif args.plan_allocation and regular == 'install':
                        planned = next""",
)
args.output.write_text(source)
