#!/usr/bin/env python3
"""Select the predecessor entry and optional function alias pass for build probes."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('args = p.parse_args()', '''p.add_argument('--function-alias', action='store_true')
p.add_argument('--predecessor', default='1038202:1028193')
p.add_argument('--protocol-root', default='1038700')
args = p.parse_args()''')
replace("GOOSE_NATIVE_CHECKPOINT_ROOT='1038700'", 'GOOSE_NATIVE_CHECKPOINT_ROOT=args.protocol_root')
source = source.replace("GOOSE_LEASE_LOOKAHEAD=f'{launch}:1038202:1028193'", "GOOSE_LEASE_LOOKAHEAD=f'{launch}:{args.predecessor}'")
replace('            if args.exchange:\n', '''            if args.function_alias:
                e['GOOSE_NATIVE_FUNCTION_DECLARATION_ALIASES'] = '1'
            if args.exchange:
''')
args.output.write_text(source)
