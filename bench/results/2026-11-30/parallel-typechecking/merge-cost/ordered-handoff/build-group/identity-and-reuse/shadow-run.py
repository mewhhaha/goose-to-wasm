#!/usr/bin/env python3
"""Select call-side aliases and an output-preserving overlap trace."""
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


replace('args = p.parse_args()', '''p.add_argument('--aux-alias', action='store_true')
p.add_argument('--shadow-group', action='store_true')
p.add_argument('--profile-checks', action='store_true')
args = p.parse_args()''')
replace('            if args.function_alias:\n', '''            if args.aux_alias:
                e['GOOSE_NATIVE_CALL_AUX_ALIASES'] = '1'
            if args.shadow_group:
                e['GOOSE_NATIVE_SHADOW_GROUP'] = '1'
            if args.profile_checks:
                e['GOOSE_NATIVE_PROFILE_BODIES'] = '1'
            if args.function_alias:
''')
replace('''        success = (replica_ok and proc.returncode''', '''        shadow = args.shadow_group and regular != 'ordinary'
        shadow_ok = not shadow or b'LIVE_SHADOW_GROUP\\n' in proc.stderr
        success = (replica_ok and shadow_ok and proc.returncode''')
replace('''len(audits) == sum(not e[2] for e in wanted)''', '''len(audits) == (0 if shadow else sum(not e[2] for e in wanted))''')
args.output.write_text(source)
