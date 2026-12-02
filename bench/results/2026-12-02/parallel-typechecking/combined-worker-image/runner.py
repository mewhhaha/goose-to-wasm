#!/usr/bin/env python3
"""Compare worker-side join preparation and stable scope handling."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace("p.add_argument('--compare-combined', action='store_true')",
        """p.add_argument('--compare-combined', action='store_true')
p.add_argument('--compare-prepare-join', action='store_true')
p.add_argument('--early-join', choices=('choices', 'directory', 'scopes', 'all'))
p.add_argument('--compare-compile-encoders', action='store_true')
p.add_argument('--compare-split-cold', action='store_true')
p.add_argument('--compile-encoder', choices=('serial', 'split', 'shards'))
p.add_argument('--compare-first-image', action='store_true')
p.add_argument('--first-image', choices=('4', '8'))
p.add_argument('--expect-first-image-reject', action='store_true')""")
replace("        if mode == 'install-later-pair':",
        """        join_variant = mode.removeprefix('install-join-') if mode.startswith('install-join-') else args.early_join
        encoder = mode.removeprefix('install-encode-') if mode.startswith('install-encode-') else args.compile_encoder
        child_image = mode.removeprefix('install-image-') if mode.startswith('install-image-') else args.first_image
        if mode == 'install-encode-split-prepared':
            encoder = 'split'
            join_variant = 'all'
        if mode.startswith(('install-join-', 'install-encode-', 'install-image-')):
            configured_mode = 'install'
        if mode == 'install-later-pair':""")
replace("        if args.expect_prediction_reject:\n            assert args.only",
        """        if expect_compile and join_variant in ('choices', 'all'):
            e['GOOSE_FIRST_NATIVE_WORKER_CHOICES'] = '1'
        if expect_compile and join_variant in ('directory', 'all'):
            e['GOOSE_FIRST_JOIN_NODE_DIRECTORY'] = 'worker'
        if expect_compile and join_variant in ('scopes', 'all'):
            e['GOOSE_FIRST_JOIN_STABLE_SCOPE_NAMES'] = '1'
            e['GOOSE_JOIN_STABLE_SCOPE_NAMES'] = '1'
        if expect_compile and encoder in ('serial', 'split'):
            e.pop('GOOSE_FIRST_NATIVE_COMPLETE_PACK_SHARDS', None)
            if encoder == 'split':
                e['GOOSE_FIRST_NATIVE_PACK_SPLIT'] = '1'
        if expect_compile and child_image:
            e['GOOSE_FIRST_COMPILE_SNAPSHOT_IN_WORKER'] = child_image
        if expect_compile and args.profile_parts:
            e['GOOSE_FIRST_NATIVE_MERGE_PROFILE'] = '1'
        if args.expect_prediction_reject:
            assert args.only""")
replace("        compile_installed = b'LIVE_COMBINED_COMPILE_INSTALLED\\n' in lines",
        """        compile_installed = b'LIVE_COMBINED_COMPILE_INSTALLED\\n' in lines
        if expect_compile and child_image:
            stage = f'LIVE_FIRST_WORKER_IMAGE {min(jobs, int(child_image))} '.encode()
            replica_ok &= sum(line.startswith(stage) for line in lines) == 1
        if args.expect_first_image_reject:
            replica_ok &= b'NATIVE_WORKER_REJECTED 96 0\\n' in lines
        if expect_compile and encoder and jobs >= 4:
            first_events = lines[:lines.index(b'LIVE_COMBINED_COMPILE_INSTALLED\\n')] if compile_installed else lines
            if encoder == 'split':
                replica_ok &= any(line.startswith(b'LIVE_WORKER_PACK_SPLIT ') for line in first_events)
            if encoder == 'serial':
                replica_ok &= not any(line.startswith(b'LIVE_WORKER_PACK_SPLIT ') for line in first_events)
        if expect_compile and args.profile_parts and join_variant in ('choices', 'all'):
            replica_ok &= any(line.startswith(b'LIVE_JOIN_PUBLISH ') for line in lines)
        if expect_compile and join_variant in ('directory', 'all'):
            replica_ok &= any(line.startswith(b'LIVE_NODE_DIRECTORY 0 worker ') for line in lines)
        if expect_compile and join_variant in ('scopes', 'all'):
            replica_ok &= any(line.startswith(b'LIVE_STABLE_SCOPE_PREFIX ') for line in lines)""")
replace("    for index in range(args.rounds if args.only is None else 0):",
        """    if args.compare_prepare_join:
        assert args.no_proof and args.only is None and not args.early_join
        modes = ['ordinary', 'install', 'install-join-choices', 'install-join-directory',
                 'install-join-scopes', 'install-join-all']
    if args.compare_compile_encoders:
        assert args.no_proof and args.only is None and not args.compile_encoder
        modes = ['ordinary', 'install', 'install-encode-serial', 'install-encode-split']
    if args.compare_split_cold:
        assert args.no_proof and args.only is None and not args.compile_encoder and not args.early_join
        modes = ['ordinary', 'install', 'install-encode-split', 'install-encode-split-prepared']
    if args.compare_first_image:
        assert args.no_proof and args.only is None and not args.first_image
        modes = ['ordinary', 'install', 'install-image-8', 'install-image-4']
    for index in range(args.rounds if args.only is None else 0):""")
replace("            first_shards = expect_compile and bool(e.get('GOOSE_FIRST_NATIVE_COMPLETE_PACK_SHARDS'))",
        "            first_shards = expect_compile and not args.expect_first_image_reject "
        "and bool(e.get('GOOSE_FIRST_NATIVE_COMPLETE_PACK_SHARDS'))")
replace('compile_installed == (expect_compile and not expect_audit)',
        'compile_installed == (expect_compile and not expect_audit and not args.expect_first_image_reject)')
replace("            elif not args.expect_second_guard_reject:\n                replica_ok = replica_ok and not lost_page",
        "            elif not args.expect_second_guard_reject:\n"
        "                replica_ok = replica_ok and lost_page == args.expect_first_image_reject")
output.write_text(value)
