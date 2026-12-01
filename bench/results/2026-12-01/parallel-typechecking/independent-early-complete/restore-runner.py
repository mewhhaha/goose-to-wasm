"""Compare seam and full page repair in the independent configuration."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()


def replace(old, new):
    global code
    assert code.count(old) == 1, old
    code = code.replace(old, new)


replace("p.add_argument('--expect-second-guard-reject', action='store_true')",
        "p.add_argument('--expect-second-guard-reject', action='store_true')\n"
        "p.add_argument('--compare-terminal-restore', action='store_true')")
replace('            if restore and triple:', '            if restore and (triple or (dual and args.payload_first_root)):')
replace("        if restore and triple and regular != 'ordinary':",
        "        if restore and (triple or (dual and args.payload_first_root)) and regular == 'install':")
replace('    for index in range(args.rounds if args.only is None else 0):', '''    if args.compare_terminal_restore:
        assert args.dual and args.payload_first_root and args.no_proof and not args.only
        modes = ['ordinary', 'install', 'install-restore-seam', 'install-restore-full']
    for index in range(args.rounds if args.only is None else 0):''')
destination.write_text(code)
