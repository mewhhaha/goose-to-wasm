"""Add guarded private node rows and an unaffected compiler reference."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()


def replace(old, new):
    global code
    if code.count(old) != 1:
        raise ValueError(f'Expected unique harness anchor: {old}')
    code = code.replace(old, new)


replace("p.add_argument('--stream-plan', type=Path)", """p.add_argument('--stream-plan', type=Path)
p.add_argument('--node-rows', choices=('coordinator', 'workers', 'both'))
p.add_argument('--node-plan', type=Path)
p.add_argument('--compare-node-rows', action='store_true')
p.add_argument('--compare-workers', action='store_true')
p.add_argument('--baseline-compiler', type=Path)
p.add_argument('--wide-compiler', type=Path)""")
replace("'GOOSE_NATIVE_', 'GOOSE_CYCLE_', 'GOOSE_PEER_'))}",
        "'GOOSE_NATIVE_', 'GOOSE_CYCLE_', 'GOOSE_PEER_', 'GOOSE_EARLY_NODE_ROWS'))}")
replace("    def run(mode, jobs, kind, index):\n        e = env.copy()", """    def run(arm, jobs, kind, index):
        reference = arm.startswith('reference-')
        wide = arm.startswith('wide-')
        mode = arm.removeprefix('reference-').removeprefix('wide-')
        e = env.copy()""")
replace("        if mode != 'ordinary' and snapshot_variant:", """        private_rows = mode.removeprefix('install-row-') if mode.startswith('install-row-') else args.node_rows
        if mode != 'ordinary' and private_rows:
            assert args.node_plan and snapshot_variant == 'file' and not args.async_snapshot
            plan = args.node_plan
            e['GOOSE_EARLY_NODE_ROWS'] = private_rows
            if mode.startswith('install-row-'):
                configured_mode = 'install'
        if mode != 'ordinary' and snapshot_variant:""")
replace("        cmd = ['timeout', '75', *options, '--jobs', str(jobs)]", """        binary = str(args.baseline_compiler.resolve()) if reference else options[0]
        if wide:
            binary = str(args.wide_compiler.resolve())
        cmd = ['timeout', '75', binary, *options[1:], '--jobs', str(jobs)]""")
replace("        if mirror and regular != 'ordinary' and not args.expect_sparse_reject:", """        if private_rows and regular != 'ordinary' and not args.expect_sparse_reject:
            starts = sorted(line.split()[1] for line in lines if line.startswith(b'LIVE_BODY_ROWS_START '))
            expected_starts = {'coordinator': [b'P'], 'workers': [b'W', b'W'], 'both': [b'P', b'W', b'W']}
            replica_ok &= starts == expected_starts[private_rows]
        if mirror and regular != 'ordinary' and not args.expect_sparse_reject:""")
replace("        row = dict(arm=mode,", "        row = dict(arm=arm,")
replace("        trace.write(f'RUN {mode}", "        trace.write(f'RUN {arm}")
replace("        print(mode, jobs, kind, index,", "        print(arm, jobs, kind, index,")
replace("    for index in range(args.rounds if args.only is None else 0):", """    if args.compare_node_rows:
        assert args.no_proof and not args.only and not args.node_rows
        modes = ['ordinary', 'install', 'install-row-coordinator', 'install-row-both']
    if args.compare_workers:
        assert args.no_proof and not args.only and not args.node_rows
        modes = ['ordinary', 'install', 'install-row-workers']
    if args.baseline_compiler:
        assert (args.compare_node_rows or args.compare_workers) and not args.affinity_library
        modes.extend(['reference-ordinary', 'reference-install'])
    if args.wide_compiler:
        assert args.compare_workers and not args.affinity_library
        modes.append('wide-install-row-workers')
    for index in range(args.rounds if args.only is None else 0):""")
replace("    compiler=util['digest'](args.compiler), options=options, launch=args.launch,", """    compiler=util['digest'](args.compiler),
    reference=util['digest'](args.baseline_compiler) if args.baseline_compiler else None,
    wide_compiler=util['digest'](args.wide_compiler) if args.wide_compiler else None,
    options=options, launch=args.launch,""")
destination.write_text(code)
