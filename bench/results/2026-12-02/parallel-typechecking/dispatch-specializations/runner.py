#!/usr/bin/env python3
"""Account for the compile worker in the dispatch schedule's trace checks."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


replace(
    """        expected_packets = 1 if args.expect_abandoned_packet else 3 if triple else 2""",
    """        dispatch = triple and expect_compile and args.stream_call == 1035240 and launch == 635492
        expected_packets = (1 if args.expect_abandoned_packet else 3 if triple else 2) + int(dispatch)""",
)
replace(
    """            expected_owners = [b'0', b'1', b'1'] if triple else [b'0', b'1', b'2'] if continued else [b'0', b'1']""",
    """            expected_owners = ([b'0', b'0', b'1', b'1'] if dispatch else
                               [b'0', b'1', b'1'] if triple else
                               [b'0', b'1', b'2'] if continued else [b'0', b'1'])""",
)
replace(
    """            expected = (encoded_packets if jobs > 2 else 0) - int(sharded_pack and jobs == 4)""",
    """            expected = (encoded_packets if jobs > 2 else 0) - int(sharded_pack and jobs == 4)
            expected -= int(dispatch and sharded_pack and jobs == 4)""",
)
replace(
    """            pair_shards = 2 if stream_pack == 'both' and not early_fallback else 1""",
    """            pair_shards = 2 if stream_pack == 'both' and not early_fallback and not dispatch else 1""",
)
replace(
    """            replica_ok = replica_ok and sum(line.startswith(b'LIVE_JOIN_DOMAIN_WORKERS ') for line in lines) == 3""",
    """            replica_ok = replica_ok and sum(line.startswith(b'LIVE_JOIN_DOMAIN_WORKERS ') for line in lines) == 3 + int(dispatch)""",
)
replace(
    "p.add_argument('--compare-prepare-reuse', action='store_true')",
    """p.add_argument('--compare-prepare-reuse', action='store_true')
p.add_argument('--compare-dispatch-cost', action='store_true')""",
)
replace(
    "        if mode in ('install-cohort', 'install-effects', 'install-returns'):\n",
    """        if mode == 'install-returns-pack':
            mode = 'install-pack'
        if mode in ('install-cohort', 'install-effects', 'install-returns'):
""",
)
replace(
    "            if arm in ('install-effects', 'install-returns'):\n",
    "            if arm in ('install-effects', 'install-returns', 'install-returns-pack'):\n",
)
replace(
    "            if arm == 'install-returns':\n",
    "            if arm in ('install-returns', 'install-returns-pack'):\n",
)
replace(
    "            'install-cohort', 'install-effects', 'install-returns')\n",
    "            'install-cohort', 'install-effects', 'install-returns', 'install-returns-pack')\n",
)
replace(
    "            expected = (encoded_packets if jobs > 1 else 0) - int(sharded_pack)\n",
    """            expected = (encoded_packets if jobs > 1 else 0) - int(sharded_pack)
            expected -= int(dispatch and sharded_pack)
""",
)
replace(
    "        modes = ['ordinary', 'install-cohort', 'install-effects', 'install-returns']\n",
    """        modes = ['ordinary', 'install-cohort', 'install-effects', 'install-returns']
    if args.compare_dispatch_cost:
        assert args.compare_prepare_reuse
        modes = ['ordinary', 'install-returns', 'install-returns-pack']
""",
)
args.output.write_text(source)
