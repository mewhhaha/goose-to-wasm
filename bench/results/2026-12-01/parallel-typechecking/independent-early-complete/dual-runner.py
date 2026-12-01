"""Verify distinct root receipts for the independent Blot2 pair."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()
needle = """                replica_ok &= all(any(line.startswith(tag) for line in lines) for tag in
                                  (b'LIVE_PAYLOAD_ROOT_VERIFIED ', b'LIVE_PAYLOAD_ROOT_CARRIED '))"""
replacement = """                receipts = (b'LIVE_PAYLOAD_ROOT_VERIFIED ', b'LIVE_ROOT_INPUT_COALESCED ') if dual else (
                            b'LIVE_PAYLOAD_ROOT_VERIFIED ', b'LIVE_PAYLOAD_ROOT_CARRIED ')
                replica_ok &= all(any(line.startswith(tag) for line in lines) for tag in receipts)"""
assert code.count(needle) == 1
code = code.replace(needle, replacement)
needle = '            if args.expansion_ledger:'
assert code.count(needle) == 1
code = code.replace(needle, '            if args.expansion_ledger and (dual or not args.payload_first_root):')
needle = "p.add_argument('--stream-inventory', action='store_true')"
assert code.count(needle) == 1
code = code.replace(needle, needle + "\n" + "p.add_argument('--expect-second-guard-reject', action='store_true')")
needle = "        if args.payload_first_root and regular != 'ordinary' and not (snapshot_variant and args.expect_sparse_reject):"
assert code.count(needle) == 1
code = code.replace(needle, needle[:-1] + " and not args.expect_second_guard_reject:")
needle = "if sharded_pack and regular != 'ordinary' and not args.expect_sparse_reject and not args.stream_inventory:"
assert code.count(needle) == 1
code = code.replace(needle, needle[:-1] + " and not args.expect_second_guard_reject:")
needle = "        if snapshot_variant and regular != 'ordinary':\n"
assert code.count(needle) == 1
code = code.replace(needle, needle + """            if args.expect_second_guard_reject:
                assert dual and args.only == 'install' and not args.expect_sparse_reject
                wanted = [(0, 1028193, 1)]
                replica_ok &= lost_page and any(line.startswith(b'LIVE_KEYED_HOLE ') for line in lines)
                replica_ok &= any(line.startswith(b'LIVE_PAYLOAD_ROOT_VERIFIED ') for line in lines)
""")
needle = '            else:\n                replica_ok = replica_ok and not lost_page'
assert code.count(needle) == 1
code = code.replace(needle, needle.replace('else:', 'elif not args.expect_second_guard_reject:'))
needle = "p.add_argument('--expect-second-guard-reject', action='store_true')"
assert code.count(needle) == 1
code = code.replace(needle, needle + "\n" + "p.add_argument('--compare-stream-plan', action='append', type=Path, default=[])")
needle = "        if mode != 'ordinary' and snapshot_variant:\n            assert args.stream_plan and not args.stream_inventory\n            e.update(GOOSE_EARLY_STREAM_PLAN=str(args.stream_plan.resolve()),"
assert code.count(needle) == 1
code = code.replace(needle, """        plan = args.stream_plan
        if mode.startswith('install-plan-'):
            plan = args.compare_stream_plan[int(mode.removeprefix('install-plan-'))]
            configured_mode = 'install'
        if mode != 'ordinary' and snapshot_variant:
            assert plan and not args.stream_inventory
            e.update(GOOSE_EARLY_STREAM_PLAN=str(plan.resolve()),""")
needle = '    for index in range(args.rounds if args.only is None else 0):'
assert code.count(needle) == 1
code = code.replace(needle, """    if args.compare_stream_plan:
        assert args.stream_snapshot and args.stream_plan and not args.only and args.no_proof
        modes = ['ordinary', 'install', *(f'install-plan-{i}' for i, _ in enumerate(args.compare_stream_plan))]
""" + needle)
destination.write_text(code)
