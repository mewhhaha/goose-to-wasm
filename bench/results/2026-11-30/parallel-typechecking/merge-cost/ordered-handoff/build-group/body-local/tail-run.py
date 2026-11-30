#!/usr/bin/env python3
"""Exercise shared body tails and compare post-body checker state."""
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
    """p.add_argument('--build-capture', choices=('span', 'descendant', 'ordered-range', 'ordered-prefix'))""",
    """p.add_argument('--build-capture', choices=('span', 'descendant', 'ordered-range', 'ordered-prefix', 'ordered-tails'))
p.add_argument('--build-hash', action='store_true')
p.add_argument('--compare-build-tails', action='store_true')
p.add_argument('--descendant-tails', action='store_true')""",
)
replace(
    """assert args.build_capture != 'descendant'""",
    """assert not args.compare_build_tails or args.build_capture == 'ordered-range'
assert not args.build_hash or args.build_capture
assert not args.descendant_tails or args.build_capture == 'descendant'
assert args.build_capture != 'descendant'""",
)
replace(
    """        snapshot = None
        snapshot_hybrid""",
    """        build_capture = 'ordered-tails' if name.endswith('-tails') else args.build_capture
        name = name.removesuffix('-tails')
        snapshot = None
        snapshot_hybrid""",
)
source = source.replace("if args.build_capture and regular", "if build_capture and regular")
source = source.replace("if args.build_capture in ('span', 'descendant'):", "if build_capture in ('span', 'descendant'):")
source = source.replace("if args.build_capture == 'descendant':", "if build_capture == 'descendant':")
source = source.replace("if args.build_capture == 'ordered-prefix':", "if build_capture == 'ordered-prefix':")
replace(
    """                    e['GOOSE_NATIVE_BUILD_DESCENDANT'] = '1'
            else:""",
    """                    e['GOOSE_NATIVE_BUILD_DESCENDANT'] = '1'
                    if args.descendant_tails:
                        e['GOOSE_DELTA_SHARE_TAILS'] = '1'
            else:""",
)
replace(
    """                if build_capture == 'ordered-prefix':
                    e['GOOSE_DELTA_REUSE_PREFIX'] = '1'
            e['GOOSE_DELTA_PROFILE_TABLES'] = '1'""",
    """                if build_capture == 'ordered-prefix':
                    e['GOOSE_DELTA_REUSE_PREFIX'] = '1'
                if build_capture == 'ordered-tails':
                    e['GOOSE_DELTA_SHARE_TAILS'] = '1'
            if args.build_hash:
                e['GOOSE_NATIVE_BUILD_HASH'] = '1'
            e['GOOSE_DELTA_PROFILE_TABLES'] = '1'""",
)
replace(
    """                build_ok = len(build_delta) == 1
        success""",
    """                build_ok = len(build_delta) == 1
                if build_capture == 'ordered-tails':
                    build_ok = build_ok and any(line.startswith(b'LIVE_LOCAL_SHARED_BYTES ') for line in lines)
        success""",
)
replace(
    """    modes = ['ordinary', 'install']""",
    """    modes = ['ordinary', 'install']
    if args.compare_build_tails:
        modes.append('install-tails')""",
)
args.output.write_text(source)
