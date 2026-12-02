#!/usr/bin/env python3
"""Compare private links with the original and expanded first-worker mirrors."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace("p.add_argument('--compare-guarded-fields', action='store_true')",
        """p.add_argument('--compare-guarded-fields', action='store_true')
p.add_argument('--compare-links', action='store_true')
p.add_argument('--compare-mirror-granules', action='store_true')
p.add_argument('--worker-mirror', type=Path)
p.add_argument('--single-granule', action='store_true')
p.add_argument('--cold-candidate', choices=('links', 'mirror', 'mirror-single', 'links-mirror'))""")
replace("""        reference = mode == 'ordinary-reference'
        if reference:
            mode = 'ordinary'""", """        reference = mode in ('ordinary-reference', 'install-old-fields')
        if mode == 'ordinary-reference':
            mode = 'ordinary'
        elif mode in ('install-links', 'install-links-mirror', 'install-old-fields'):
            mode = 'install-dense-guarded'
        elif mode in ('install-mirror', 'install-mirror-single'):
            mode = 'install'""")
replace("        if dense:\n            e['GOOSE_FIRST_NATIVE_DENSE_FIELDS'] = layout", """        if arm in ('install-mirror', 'install-mirror-single', 'install-links-mirror'):
            assert args.worker_mirror
            e['GOOSE_FIRST_NATIVE_DUAL_SNAPSHOT_PLAN'] = str(args.worker_mirror.resolve())
        if expect_compile and (arm == 'install-mirror-single' or args.single_granule):
            e['GOOSE_FIRST_NATIVE_GRANULE'] = '1'
        if dense:
            e['GOOSE_FIRST_NATIVE_DENSE_FIELDS'] = layout""")
replace("    for index in range(args.rounds if args.only is None else 0):", """    if args.compare_links:
        assert args.no_proof and args.only is None and not args.dense_layout
        assert args.worker_mirror and args.reference_compiler
        modes = ['ordinary', 'install', 'install-old-fields', 'install-links',
                 'install-mirror', 'install-mirror-single', 'install-links-mirror']
    if args.compare_mirror_granules:
        assert args.no_proof and args.only is None and not args.dense_layout and args.worker_mirror
        modes = ['ordinary', 'install', 'install-mirror', 'install-mirror-single']
    if args.cold_candidate:
        assert args.no_proof and args.only is None and not args.dense_layout
        modes = ['ordinary', 'install', f'install-{args.cold_candidate}']
    for index in range(args.rounds if args.only is None else 0):""")
replace("    compiler=util['digest'](args.compiler), options=options, launch=args.launch,", """    compiler=util['digest'](args.compiler), options=options, launch=args.launch,
    worker_mirror=(dict(path=str(args.worker_mirror.resolve()), sha256=util['digest'](args.worker_mirror))
                   if args.worker_mirror else None),""")
target.write_text(value)
