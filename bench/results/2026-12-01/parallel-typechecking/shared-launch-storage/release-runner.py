"""Compare snapshot copy concurrency and launcher page retirement."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()


def replace(old, new):
    global code
    if code.count(old) != 1:
        raise ValueError(f'Expected unique harness anchor: {old}')
    code = code.replace(old, new)


replace("p.add_argument('--compare-async-snapshot', action='store_true')", """p.add_argument('--compare-async-snapshot', action='store_true')
p.add_argument('--compare-copy-lanes', action='store_true')
p.add_argument('--async-copy-jobs', type=int, choices=range(1, 9))
p.add_argument('--async-release', action='store_true')""")
replace("        asynchronous = args.async_snapshot or mode == 'install-async-image'", """        asynchronous = args.async_snapshot or mode.startswith('install-async-')
        release = args.async_release or mode.startswith('install-async-release')
        copy_jobs = 4 if mode.endswith('-four') else args.async_copy_jobs""")
replace("            configured_mode = 'install' if mode == 'install-async-image' else configured_mode", """            if release:
                e['GOOSE_EARLY_ASYNC_RELEASE'] = '1'
            if copy_jobs:
                e['GOOSE_EARLY_ASYNC_COPY_JOBS'] = str(copy_jobs)
            if mode.startswith('install-async-'):
                configured_mode = 'install'""")
replace("            replica_ok &= sum(line.startswith(b'LIVE_ASYNC_SNAPSHOT_WORKER ') for line in lines) == 1", """            replica_ok &= sum(line.startswith(b'LIVE_ASYNC_SNAPSHOT_WORKER ') for line in lines) == 1
            if release:
                released = [int(line.split()[1]) for line in lines if line.startswith(b'LIVE_ASYNC_SNAPSHOT_RELEASE ')]
                replica_ok &= len(released) == 1 and released[0] > 0""")
replace('    for index in range(args.rounds if args.only is None else 0):', '''    if args.compare_copy_lanes:
        assert args.no_proof and not args.only and not args.async_snapshot
        modes = ['ordinary', 'install', 'install-async-image', 'install-async-copy-four',
                 'install-async-release', 'install-async-release-four']
    for index in range(args.rounds if args.only is None else 0):''')
destination.write_text(code)
