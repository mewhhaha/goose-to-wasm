"""Add separately selectable join variants to the replay runner."""
import sys
from pathlib import Path

source, output = map(Path, sys.argv[1:])
code = source.read_text()

def replace(old, new):
    global code
    if code.count(old) != 1:
        raise ValueError(f"expected one occurrence of {old!r}, found {code.count(old)}")
    code = code.replace(old, new, 1)

replace("p.add_argument('--compare-replay', action='store_true')", """p.add_argument('--compare-replay', action='store_true')
p.add_argument('--replay-merge', choices=('choices', 'syntax', 'scan', 'combined'))
p.add_argument('--compare-merge', nargs='+', choices=('choices', 'syntax', 'scan', 'combined'))""")
replace("""        name, _, other_launch = mode.partition('@')
        replay =""", """        name, _, other_launch = mode.partition('@')
        name, _, merge_variant = name.partition('+')
        merge_variant = merge_variant or args.replay_merge
        replay =""")
replace("""            if args.join_map_trace:
                e['GOOSE_NATIVE_JOIN_MAP_TRACE'] = '1'""", """            if args.join_map_trace:
                e['GOOSE_NATIVE_JOIN_MAP_TRACE'] = '1'
            if merge_variant in ('choices', 'combined'):
                e['GOOSE_NATIVE_WORKER_CHOICES'] = '1'
            if merge_variant in ('syntax', 'combined'):
                e['GOOSE_NATIVE_ASYNC_SYNTAX'] = '1'
            if merge_variant in ('scan', 'combined'):
                e['GOOSE_NATIVE_SELECTIVE_REWRITE'] = '1'""")
replace("""        modes.append('install-replay')
    for index""", """        modes.append('install-replay')
    if args.compare_merge:
        assert args.compare_replay and not args.replay_merge
        modes.extend(f'install-replay+{variant}' for variant in args.compare_merge)
    for index""")

output.write_text(code)
