#!/usr/bin/env python3
"""Select the direct first-checkpoint probe in the dual runner."""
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


replace(
    "p.add_argument('--dual', action='store_true')",
    "p.add_argument('--dual', action='store_true')\np.add_argument('--direct-first', action='store_true')",
)
replace(
    """            if dual:
                e['GOOSE_NATIVE_CHECKPOINT_INDEPENDENT'] = '1'""",
    """            if dual:
                e['GOOSE_NATIVE_CHECKPOINT_INDEPENDENT'] = '1'
            if args.direct_first:
                assert dual and not prelude
                e['GOOSE_NATIVE_DIRECT_FIRST'] = '1'""",
)
replace(
    "        shadow = args.shadow_group and regular != 'ordinary'",
    """        if args.direct_first and regular != 'ordinary':
            replica_ok = replica_ok and any(line.startswith(b'LIVE_DIRECT_FIRST') for line in lines)
        shadow = args.shadow_group and regular != 'ordinary'""",
)
args.output.write_text(source)
