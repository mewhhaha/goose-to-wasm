#!/usr/bin/env python3
"""Exercise the pinned prepare install and compare its final outputs."""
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


needle = """p.add_argument('--prepare-copy-root', action='store_true')"""
replace(needle, needle + """
p.add_argument('--prepare-install', action='store_true')
p.add_argument('--merge-profile', action='store_true')
p.add_argument('--phase-stats', action='store_true')""")
needle = """has_gate = args.window_gate_ms is not None or bool(args.compare_window_gate)"""
replace(needle, """if args.phase_stats:
    args.plain_output = False
if args.prepare_install:
    assert args.stream_callee == 1028544 and args.prepare_copy_root
    assert not args.prepare_origins and not args.prepare_root_trace
    assert not args.only or args.only == 'install'

""" + needle)
replace("""assert args.extra_alias and args.only == 'audit-second'""",
        """assert args.extra_alias and (args.only == 'audit-second' or args.prepare_install)""")
replace("""assert args.prepare_origins and args.mapped_declarations""",
        """assert (args.prepare_origins or args.prepare_install) and args.mapped_declarations""")
needle = """                assert args.prepare_root_mode == 'early' and args.prepare_differences"""
replace(needle, """                assert args.prepare_root_mode == 'early' and (args.prepare_differences or args.prepare_install)
                if args.prepare_install:
                    e['GOOSE_NATIVE_PREPARE_DIFFERENCES'] = '1'
                if args.merge_profile:
                    e['GOOSE_NATIVE_MERGE_PROFILE'] = '1'""")
needle = """        if args.expect_abandoned_packet:
            assert regular"""
replace(needle, """        if args.prepare_install and regular != 'ordinary':
            wanted[1] = (1, args.stream_callee, int(regular != 'audit-second'))
        if args.expect_abandoned_packet:
            assert regular""")
needle = """    if args.only:
        run(args.only, 8, 'wasm', -1)
    elif not args.no_proof:"""
replace(needle, """    if args.only:
        run(args.only, 8, 'wasm', -1)
    elif args.prepare_install and not args.no_proof:
        for jobs in (1, 4, 8):
            for kind in ('wasm', 'ir'):
                run('install', jobs, kind, -1)
    elif not args.no_proof:""")
args.output.write_text(source)
