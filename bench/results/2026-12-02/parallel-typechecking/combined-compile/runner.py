#!/usr/bin/env python3
"""Compare compile and the early pair separately and in one cold build."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace("p.add_argument('--compare-launch', action='append', type=int, default=[])",
        "p.add_argument('--compare-launch', action='append', type=int, default=[])\n"
        "p.add_argument('--compare-combined', action='store_true')\n"
        "p.add_argument('--compare-prediction', action='store_true')\n"
        "p.add_argument('--expect-prediction-reject', action='store_true')")
replace("        if mode != 'ordinary' and join_variant:",
        """        if mode == 'install-later-pair':
            configured_mode = 'install'
        if mode == 'install-predict':
            configured_mode = 'install'
            e['GOOSE_EARLY_PAYLOAD_PREDICT'] = '1'
        if mode == 'install-compile':
            configured_mode = 'ordinary'
            e['GOOSE_DELTA_CALLS'] = '0'
        if mode in ('ordinary', 'install-later-pair'):
            e = {key: value for key, value in e.items() if not key.startswith('GOOSE_FIRST_')}
        expect_compile = bool(e.get('GOOSE_FIRST_LEASE_LOOKAHEAD'))
        if mode != 'ordinary' and join_variant:""")
replace("            replica_ok = replica_ok and markers == (2 if stream_pack == 'both' and not early_fallback else 1)",
        """            pair_shards = 2 if stream_pack == 'both' and not early_fallback else 1
            first_shards = expect_compile and bool(e.get('GOOSE_FIRST_NATIVE_COMPLETE_PACK_SHARDS'))
            replica_ok = replica_ok and markers == pair_shards + int(first_shards)""")
replace("        out.unlink(missing_ok=True)",
        """        if args.expect_prediction_reject:
            assert args.only == 'install' and e.get('GOOSE_EARLY_PAYLOAD_PREDICT')
            e['GOOSE_NATIVE_PAYLOAD_FIRST_MISS'] = '1'
        out.unlink(missing_ok=True)""")
replace("        success = (replica_ok and shadow_ok",
        """        compile_installed = b'LIVE_COMBINED_COMPILE_INSTALLED\\n' in lines
        if args.expect_prediction_reject:
            wanted = []
            replica_ok = b'LIVE_PAYLOAD_ROOT_REJECT\\n' in lines
        if regular != 'ordinary' and e.get('GOOSE_EARLY_PAYLOAD_PREDICT'):
            replica_ok &= b'LIVE_PAYLOAD_PREDICTION_USED\\n' in lines
        expect_audit = expect_compile and e.get('GOOSE_FIRST_NATIVE_STATE') == 'trial'
        compile_audit = audits.pop(0) if expect_audit and audits else None
        replica_ok &= (compile_installed == (expect_compile and not expect_audit)
                       and (not expect_audit or (compile_audit is not None and compile_audit[1] == 0)))
        success = (replica_ok and shadow_ok""")
replace("                   checkpoints=events, audits=audits, packets=packets, frozen=frozen, shared=shared)",
        """                   checkpoints=events, audits=audits, packets=packets, frozen=frozen, shared=shared,
                   compile_installed=compile_installed, compile_audit=compile_audit)""")
replace("    for index in range(args.rounds if args.only is None else 0):",
        """    if args.compare_combined:
        assert args.no_proof and args.only is None
        modes = ['ordinary', 'install-compile', 'install-later-pair', 'install']
    if args.compare_prediction:
        assert args.no_proof and args.only is None
        modes = ['ordinary', 'install', 'install-predict']
    for index in range(args.rounds if args.only is None else 0):""")
output.write_text(value)
