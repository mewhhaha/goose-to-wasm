"""Select borrowing from the backing allocated by each Blot2 run."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()


def replace(old, new):
    global code
    if code.count(old) != 1:
        raise ValueError(f'Expected unique harness anchor: {old}')
    code = code.replace(old, new)


replace("p.add_argument('--compare-terminal-restore', action='store_true')", """p.add_argument('--compare-terminal-restore', action='store_true')
p.add_argument('--startup-plan', type=Path)
p.add_argument('--compare-startup-plan', action='append', type=Path, default=[])
p.add_argument('--arena-slots', action='store_true')
p.add_argument('--async-snapshot', action='store_true')
p.add_argument('--compare-async-snapshot', action='store_true')
p.add_argument('--borrow', choices=('full', 'partial', 'copied'), default='full')""")
replace("        name, _, other_launch = configured_mode.partition('@')", """        asynchronous = args.async_snapshot or mode == 'install-async-image'
        if asynchronous and configured_mode != 'ordinary':
            assert args.dual and args.payload_first_root and snapshot_variant == 'file'
            assert not args.startup_plan and not args.stream_inventory
            e['GOOSE_EARLY_ASYNC_SNAPSHOT'] = '1'
            configured_mode = 'install' if mode == 'install-async-image' else configured_mode
        startup = args.startup_plan
        borrowing = args.borrow
        if mode.startswith('install-startup-'):
            plan_index = int(mode.removeprefix('install-startup-'))
            startup = args.compare_startup_plan[plan_index]
            borrowing = 'full' if plan_index == 0 else 'partial'
            configured_mode = 'install'
        if configured_mode != 'ordinary' and args.arena_slots:
            e['GOOSE_NATIVE_ARENA_SLOTS'] = '1'
        if startup and configured_mode != 'ordinary':
            assert args.dual and args.payload_first_root and snapshot_variant == 'file'
            e['GOOSE_NATIVE_LIVE_ARENAS'] = str(startup.resolve())
            if borrowing == 'partial':
                e['GOOSE_JOIN_BORROW_SCRATCH'] = '1'
            if args.validate_mirror_pages:
                e['GOOSE_NATIVE_LAUNCH_MIRROR_VALIDATE_PAGES'] = '1'
        name, _, other_launch = configured_mode.partition('@')""")
replace('assert not args.validate_mirror_pages or args.mirror_pages',
        'assert not args.validate_mirror_pages or args.mirror_pages or args.startup_plan')
replace('        success = (replica_ok and shadow_ok', '''        if startup and regular != 'ordinary':
            full = any(line.startswith(b'LIVE_ARENA_BORROW ') for line in lines)
            partial = any(line.startswith(b'LIVE_ARENA_PARTIAL ') for line in lines)
            copied = [int(line.split()[1]) for line in lines if line.startswith(b'LIVE_HYBRID_COPIED ')]
            replica_ok &= any(line.startswith(b'LIVE_ARENA_PRIVATE ') for line in lines)
            replica_ok &= ([0] == copied and full and not partial) if borrowing == 'full' else (
                          len(copied) == 1 and copied[0] > 0 and not full and (partial == (borrowing == 'partial')))
        if asynchronous and regular != 'ordinary':
            replica_ok &= sum(line.startswith(b'LIVE_ASYNC_SNAPSHOT_WORKER ') for line in lines) == 1
        success = (replica_ok and shadow_ok''')
replace('    for index in range(args.rounds if args.only is None else 0):', '''    if args.compare_async_snapshot:
        assert args.no_proof and not args.only and not args.async_snapshot
        modes = ['ordinary', 'install', 'install-async-image']
    if args.compare_startup_plan:
        assert args.no_proof and not args.only and not args.startup_plan
        modes = ['ordinary', 'install', *(f'install-startup-{i}' for i, _ in enumerate(args.compare_startup_plan))]
    for index in range(args.rounds if args.only is None else 0):''')
destination.write_text(code)
