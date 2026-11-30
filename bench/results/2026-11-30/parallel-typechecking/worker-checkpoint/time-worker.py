#!/usr/bin/env python3
"""Compare streamed and standalone installation with the same executable."""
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


mark = "p.add_argument('--launch', type=int)"
replace(mark, mark + '''
p.add_argument('--checkpoint-root', type=int)
p.add_argument('--attach', choices=('audit', 'on'))''')
replace("            pair = groups[mode.removesuffix('-shared').removesuffix('-verbose')]",
        """            pair = groups[mode.split('-', 1)[0]]
            if args.checkpoint_root:
                e['GOOSE_NATIVE_LOOK_BRIEF'] = '1'
            if 'checkpoint' in mode.split('-'):
                e['GOOSE_NATIVE_CHECKPOINT_ROOT'] = str(args.checkpoint_root)
            if args.attach:
                e['GOOSE_NATIVE_CHECKPOINT_ATTACH'] = args.attach""")
mark = "            if args.brief and not mode.endswith('-verbose'):"
replace(mark, """            # Both arms use the same isolated effect inputs on this witness.
            if args.checkpoint_root:
                e.pop('GOOSE_LEASE_EXCHANGE', None)
""" + mark)
mark = "    if args.verbose_control:"
replace(mark, """    if args.checkpoint_root:
        arms.extend(name + '-checkpoint-shared' for name in variants)
""" + mark)
mark = "            if line.startswith(b'LIVE_SHARED_APPEND '):"
replace(mark, """            if line.startswith(b'LIVE_CHECKPOINT_ATTACH '):
                audit = list(map(int, line.split()[1:]))
                row.setdefault('mapped_appends', []).append(audit)
            if line.startswith(b'LIVE_CHECKPOINT '):
                root, target, ran = map(int, line.split()[1:])
                row['checkpoint'] = {'root': root, 'target': target, 'worker_ns': ran}
""" + mark)
mark = "    groups=groups, brief=args.brief,"
replace(mark, mark + " checkpoint_root=args.checkpoint_root, attach=args.attach,")
args.output.write_text(s)
