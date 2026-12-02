#!/usr/bin/env python3
"""Add matched node-publication comparisons to the three-checkpoint runner."""
from pathlib import Path
import sys


def replace_once(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


base = Path(sys.argv[1]).read_text()
base = replace_once(base, "p.add_argument('--compare-mirror-granules', action='store_true')",
                    """p.add_argument('--compare-mirror-granules', action='store_true')
p.add_argument('--compare-body-spans', choices=('phase', 'cold'))""")
base = replace_once(base, """        e = env.copy()
        snapshot_mode =""", """        span = {'install-span-prefix': 'prefix', 'install-span-append': 'append',
                'install-span-both': 'both'}.get(arm)
        if span:
            mode = 'install'
        e = env.copy()
        if span:
            e['GOOSE_BODY_SPAN_APPLY'] = span
        snapshot_mode =""")
base = replace_once(base, """    for index in range(args.rounds if args.only is None else 0):""",
                    """    if args.compare_body_spans:
        assert args.no_proof and args.only is None and args.reference_compiler
        modes = ['ordinary', 'ordinary-reference', 'install', 'install-span-both',
                 'install-span-append']
        if args.compare_body_spans == 'phase':
            modes.insert(-1, 'install-span-prefix')
    for index in range(args.rounds if args.only is None else 0):""")
Path(sys.argv[2]).write_text(base)
