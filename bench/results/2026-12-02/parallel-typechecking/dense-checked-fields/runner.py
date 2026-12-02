#!/usr/bin/env python3
"""Compare guarded rows, inherited rows, and private checked attributes."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace("p.add_argument('--compare-combined', action='store_true')",
        """p.add_argument('--compare-combined', action='store_true')
p.add_argument('--compare-dense-fields', action='store_true')
p.add_argument('--compare-fused-cold', action='store_true')
p.add_argument('--compare-guarded-fields', action='store_true')
p.add_argument('--reference-compiler', type=Path)
p.add_argument('--dense-layout', choices=('inherited', 'materialize', 'fused', 'guarded'))
p.add_argument('--dense-node-plan', type=Path)
p.add_argument('--inventory-fields', action='store_true')
p.add_argument('--expect-dense-reject', action='store_true')""")
replace("        if mode == 'install-later-pair':",
        """        layout = args.dense_layout
        if mode.startswith('install-dense-'):
            layout = mode.removeprefix('install-dense-')
            configured_mode = 'install'
        if mode == 'install-later-pair':""")
replace("        expect_compile = bool(e.get('GOOSE_FIRST_LEASE_LOOKAHEAD'))",
        """        expect_compile = bool(e.get('GOOSE_FIRST_LEASE_LOOKAHEAD'))
        dense = expect_compile and layout in ('materialize', 'fused', 'guarded')
        if expect_compile and layout and layout != 'guarded':
            assert args.dense_node_plan
            e['GOOSE_FIRST_NATIVE_DUAL_SNAPSHOT_PLAN'] = str(args.dense_node_plan.resolve())
        if dense:
            e['GOOSE_FIRST_NATIVE_DENSE_FIELDS'] = layout
        if expect_compile and args.profile_parts:
            e['GOOSE_FIRST_NATIVE_MERGE_PROFILE'] = '1'
        if expect_compile and args.inventory_fields:
            e.update(GOOSE_FIRST_NATIVE_FIELD_INVENTORY='1', GOOSE_NATIVE_FIELD_INVENTORY='1')""")
replace("        compile_installed = b'LIVE_COMBINED_COMPILE_INSTALLED\\n' in lines",
        """        compile_installed = b'LIVE_COMBINED_COMPILE_INSTALLED\\n' in lines
        if dense:
            replica_ok &= sum(line.startswith(b'LIVE_DENSE_FIELDS_BEGIN ') for line in lines) == 1
            marker = b'LIVE_DENSE_FIELDS_END ' if layout == 'materialize' else b'LIVE_DENSE_FIELDS_FUSED '
            replica_ok &= sum(line.startswith(marker) for line in lines) == int(not args.expect_dense_reject)
            if layout == 'guarded':
                replica_ok &= sum(line.startswith(b'LIVE_DENSE_GUARDED_INPUT ') for line in lines) == 1
        else:
            replica_ok &= not any(line.startswith(b'LIVE_DENSE_FIELDS_BEGIN ') for line in lines)
        if args.expect_dense_reject:
            replica_ok &= b'NATIVE_WORKER_REJECTED 96 0\\n' in lines
        if expect_compile and args.inventory_fields:
            replica_ok &= sum(line.startswith(b'LIVE_DENSE_FIELD_INVENTORY ') for line in lines) == 3""")
replace("            first_shards = expect_compile and bool(e.get('GOOSE_FIRST_NATIVE_COMPLETE_PACK_SHARDS'))",
        "            first_shards = expect_compile and not args.expect_dense_reject "
        "and bool(e.get('GOOSE_FIRST_NATIVE_COMPLETE_PACK_SHARDS'))")
replace('compile_installed == (expect_compile and not expect_audit)',
        'compile_installed == (expect_compile and not expect_audit and not args.expect_dense_reject)')
replace("            elif not args.expect_second_guard_reject:\n                replica_ok = replica_ok and not lost_page",
        "            elif not args.expect_second_guard_reject:\n"
        "                replica_ok = replica_ok and lost_page == args.expect_dense_reject")
replace("    for index in range(args.rounds if args.only is None else 0):",
        """    if args.compare_dense_fields:
        assert args.no_proof and args.only is None and not args.dense_layout
        modes = ['ordinary', 'install', 'install-dense-inherited',
                 'install-dense-materialize', 'install-dense-fused']
    if args.compare_fused_cold:
        assert args.no_proof and args.only is None and not args.dense_layout and args.reference_compiler
        modes = ['ordinary', 'ordinary-reference', 'install', 'install-dense-fused']
    if args.compare_guarded_fields:
        assert args.no_proof and args.only is None and not args.dense_layout
        modes = ['ordinary', 'install', 'install-dense-guarded']
    for index in range(args.rounds if args.only is None else 0):""")
replace("    def run(mode, jobs, kind, index):\n        e = env.copy()",
        """    def run(mode, jobs, kind, index):
        arm = mode
        reference = mode == 'ordinary-reference'
        if reference:
            mode = 'ordinary'
        e = env.copy()""")
replace("        cmd = ['timeout', '75', *options, '--jobs', str(jobs)]",
        """        cmd = ['timeout', '75', *options, '--jobs', str(jobs)]
        if reference:
            cmd[2] = str(args.reference_compiler.resolve())""")
replace('row = dict(arm=mode, jobs=jobs,', 'row = dict(arm=arm, jobs=jobs,')
replace("trace.write(f'RUN {mode} {jobs}", "trace.write(f'RUN {arm} {jobs}")
replace('print(mode, jobs, kind, index,', 'print(arm, jobs, kind, index,')
replace("    compiler=util['digest'](args.compiler), options=options, launch=args.launch,",
        """    compiler=util['digest'](args.compiler), options=options, launch=args.launch,
    reference_compiler=(dict(path=str(args.reference_compiler.resolve()), sha256=util['digest'](args.reference_compiler))
                        if args.reference_compiler else None),""")
target.write_text(value)
