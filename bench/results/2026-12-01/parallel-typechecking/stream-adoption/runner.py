"""Add adoption and guarded snapshot variants to the exact streamed harness."""
from pathlib import Path
import sys

source, output = map(Path, sys.argv[1:])
script = source.read_text()


def replace(old, new):
    global script
    if script.count(old) != 1:
        raise ValueError(f'Expected unique runner anchor: {old}')
    script = script.replace(old, new)


replace("p.add_argument('--freeze', action='store_true')", """p.add_argument('--freeze', action='store_true')
p.add_argument('--compare-first-join', action='store_true')
p.add_argument('--first-join', choices=('spec', 'writers', 'combined', 'parallel'))
p.add_argument('--stream-inventory', action='store_true')
p.add_argument('--stream-plan', type=Path)
p.add_argument('--stream-snapshot', choices=('copy', 'file'))
p.add_argument('--compare-stream-snapshot', nargs='+',
               choices=('copy', 'file', 'copy-writers', 'file-writers', 'file-combined'))""")
replace("        name, _, other_launch = mode.partition('@')", """        snapshot_mode = mode.removeprefix('snapshot-') if mode.startswith('snapshot-') else ''
        file_mode, _, writer_mode = snapshot_mode.partition('-')
        snapshot_variant = file_mode or args.stream_snapshot
        join_variant = mode.removeprefix('adoption-') if mode.startswith('adoption-') else args.first_join
        join_variant = writer_mode or join_variant
        configured_mode = 'install' if mode.startswith(('adoption-', 'snapshot-')) else mode
        if mode != 'ordinary' and join_variant:
            if join_variant in ('spec', 'combined'):
                e['GOOSE_NATIVE_SPEC_OWNER_PREFIX'] = '1'
            if join_variant in ('writers', 'combined', 'parallel'):
                e['GOOSE_NATIVE_PARALLEL_APPLY'] = '1'
            if join_variant in ('writers', 'combined'):
                e.update(GOOSE_NATIVE_SPLIT_APPLY='1', GOOSE_NATIVE_ASYNC_SYNTAX='1',
                         GOOSE_JOIN_SCOPE_WRITER='1', GOOSE_JOIN_STABLE_SCOPE_NAMES='1')
        if mode != 'ordinary' and args.stream_inventory:
            e.update(GOOSE_EARLY_STREAM_INVENTORY='1', GOOSE_NATIVE_WRITE_INVENTORY='1',
                     GOOSE_NATIVE_WORKER_ACCESS_PROBE='1')
        if mode != 'ordinary' and snapshot_variant:
            assert args.stream_plan and not args.stream_inventory
            e.update(GOOSE_EARLY_STREAM_PLAN=str(args.stream_plan.resolve()),
                     GOOSE_NATIVE_WORKER_HYBRID='1')
            if snapshot_variant == 'file':
                e.update(GOOSE_NATIVE_LAUNCH_MIRROR='1', GOOSE_NATIVE_LAUNCH_MIRROR_PAGES='1',
                         GOOSE_NATIVE_LAUNCH_MIRROR_GUARDS='1', GOOSE_NATIVE_SHARD_MIRROR_COPY='1')
        name, _, other_launch = configured_mode.partition('@')""")
replace("        if sharded_pack and regular != 'ordinary' and not args.expect_sparse_reject:",
        "        if sharded_pack and regular != 'ordinary' and not args.expect_sparse_reject and not args.stream_inventory:")
replace("        if args.payload_first_root and regular != 'ordinary':",
        "        if args.payload_first_root and regular != 'ordinary' and not (snapshot_variant and args.expect_sparse_reject):")
replace("        success = (replica_ok and shadow_ok", """        if snapshot_variant and regular != 'ordinary':
            replica_ok = replica_ok and b'LIVE_INHERIT_GUARDED\\n' in lines
            if args.expect_sparse_reject:
                wanted = []
                replica_ok = replica_ok and lost_page and any(line.startswith(b'LIVE_KEYED_HOLE ') for line in lines)
            else:
                replica_ok = replica_ok and not lost_page
        if args.stream_inventory and regular != 'ordinary':
            replica_ok = replica_ok and all(any(line.startswith(tag) for line in lines) for tag in
                (b'LIVE_DUAL_ACCESS_TABLE ', b'LIVE_ORDERED_WRITE '))
        success = (replica_ok and shadow_ok""")
replace('    for index in range(args.rounds if args.only is None else 0):', '''    if args.compare_first_join:
        assert args.no_proof and not args.only and not args.first_join
        modes = ['ordinary', 'install', 'adoption-spec', 'adoption-parallel',
                 'adoption-writers', 'adoption-combined']
    if args.compare_stream_snapshot:
        assert args.no_proof and not args.only and not args.stream_snapshot
        modes = ['ordinary', 'install', *('snapshot-' + arm for arm in args.compare_stream_snapshot)]
    for index in range(args.rounds if args.only is None else 0):''')
output.write_text(script)
