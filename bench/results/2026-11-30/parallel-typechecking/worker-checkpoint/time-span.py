#!/usr/bin/env python3
"""Add matched serial-boundary and coordinator resource traces to the cold runner."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace("    arms = ['ordinary', *variants]", "    arms = ['ordinary', 'serial-span', *variants]")
replace("        if mode != 'ordinary':\n            pair = groups[mode.removesuffix('-shared').removesuffix('-verbose')]",
        '''        if mode == 'serial-span':
            e.update(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=groups[variants[0]],
                     GOOSE_NATIVE_CHECKPOINT_SPAN='serial')
        elif mode != 'ordinary':
            pair = groups[mode.removesuffix('-shared').removesuffix('-verbose')]
            e['GOOSE_NATIVE_CHECKPOINT_SPAN'] = 'parallel'
''')
replace("installed == (mode != 'ordinary')", "installed == (mode not in ('ordinary', 'serial-span'))")
replace("        for line in lines:\n            if line.startswith(b'LIVE_SHARED_APPEND '):",
        """        for line in lines:
            if line.startswith(b'LIVE_CHECKPOINT_SPAN '):
                _, name, *fields = line.split()
                assert len(fields) == 4
                row[name.decode()+'_span'] = dict(zip(('wall_ns', 'user_ns', 'system_ns', 'minor'), map(int, fields)))
            if line.startswith(b'LIVE_SHARED_APPEND '):""")
args.output.write_text(s)
