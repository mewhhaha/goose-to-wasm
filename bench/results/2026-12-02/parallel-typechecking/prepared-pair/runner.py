#!/usr/bin/env python3
"""Compare the copied two-checkpoint path with an early shared file."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace("p.add_argument('--compare-async-snapshot', action='store_true')",
        """p.add_argument('--compare-async-snapshot', action='store_true')
p.add_argument('--pair-image', choices=('fallocate', 'touch'))
p.add_argument('--compare-pair-images', nargs='+', choices=('fallocate', 'touch'))
p.add_argument('--pair-warm', action='store_true')
p.add_argument('--compare-pair-warm', action='store_true')
""")
replace("        asynchronous = args.async_snapshot or mode.startswith('install-async-')",
        """        preparation = args.pair_image
        warm = args.pair_warm or mode.endswith('-warm')
        if mode.startswith('install-pair-'):
            preparation = mode.removeprefix('install-pair-').removesuffix('-warm')
            configured_mode = 'install'
        if warm and configured_mode != 'ordinary':
            assert args.dual and args.payload_first_root
            e['GOOSE_EARLY_PAIR_PACKET_WARM'] = '1'
        if preparation and configured_mode != 'ordinary':
            assert args.dual and args.payload_first_root and snapshot_variant == 'file'
            assert not args.startup_plan and not args.async_snapshot
            e['GOOSE_EARLY_PAIR_IMAGE'] = preparation
        asynchronous = args.async_snapshot or mode.startswith('install-async-')""")
replace("    if args.compare_async_snapshot:\n",
        """    if args.compare_pair_images:
        assert args.no_proof and not args.only and not args.pair_image
        modes = ['ordinary', 'install', *('install-pair-' + name for name in args.compare_pair_images)]
    if args.compare_pair_warm:
        assert args.no_proof and not args.only and not args.pair_image and not args.pair_warm
        modes = ['ordinary', 'install', 'install-pair-fallocate', 'install-pair-fallocate-warm']
    if args.compare_async_snapshot:
""")
replace("        if restore and (triple or (dual and args.payload_first_root)) and regular == 'install':",
        """        if (restore and (triple or (dual and args.payload_first_root)) and regular == 'install'
            and not (args.expect_sparse_reject or args.expect_second_guard_reject)):""")
replace("        success = (replica_ok and shadow_ok",
        """        expected_rejection = args.expect_sparse_reject or args.expect_second_guard_reject
        if preparation and configured_mode != 'ordinary':
            replica_ok = replica_ok and any(line.startswith(b'LIVE_PAIR_IMAGE_USED 1 ') for line in lines)
        if warm and configured_mode != 'ordinary' and not expected_rejection:
            stages = sorted(int(line.split()[1]) for line in lines if line.startswith(b'LIVE_PAIR_PACKET_WARM '))
            replica_ok = replica_ok and stages == [0, 1]
        success = (replica_ok and shadow_ok""")
text += "\nif any(not row['success'] for row in rows):\n    raise SystemExit(1)\n"
target.write_text(text)
