#!/usr/bin/env python3
"""Use the same frozen workload and optionally rotate the two launch calls."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()
def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace('                assert args.launch == 9721 and not args.compare_launch',
        '                assert launch in (9721, 635492)')
replace("        _, warnings = util['parse'](b''.join(line for line in lines if not line.startswith(b'LIVE_')))",
        "        _, warnings = util['parse'](b''.join(line for line in lines if not line.startswith((b'LIVE_', b'CYCLE_'))))")
replace("p.add_argument('--expect-second-guard-reject', action='store_true')",
        "p.add_argument('--expect-second-guard-reject', action='store_true')\n"
        "p.add_argument('--expect-early-second-reject', action='store_true')")
replace("        if sharded_pack and regular != 'ordinary' and not args.expect_sparse_reject and not args.stream_inventory and not args.expect_second_guard_reject:",
        """        early_fallback = args.expect_early_second_reject and launch == 635492 and regular != 'ordinary'
        if sharded_pack and regular != 'ordinary' and not args.expect_sparse_reject and not args.stream_inventory and not args.expect_second_guard_reject:""")
replace("            replica_ok = replica_ok and markers == (2 if stream_pack == 'both' else 1)",
        "            replica_ok = replica_ok and markers == (2 if stream_pack == 'both' and not early_fallback else 1)")
replace("        if args.payload_first_root and regular != 'ordinary' and not (snapshot_variant and args.expect_sparse_reject) and not args.expect_second_guard_reject:",
        """        if early_fallback:
            assert dual and not args.expect_sparse_reject
            wanted = wanted[:1]
            replica_ok &= b'NATIVE_WORKER_REJECTED 83 0\\n' in lines
            replica_ok &= any(line.startswith(b'LIVE_PAYLOAD_ROOT_VERIFIED ') for line in lines)
        if args.payload_first_root and regular != 'ordinary' and not (snapshot_variant and args.expect_sparse_reject) and not args.expect_second_guard_reject and not early_fallback:""")
output.write_text(value)
