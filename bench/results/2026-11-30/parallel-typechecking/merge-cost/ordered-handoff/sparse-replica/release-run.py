#!/usr/bin/env python3
"""Compare shared worker replica backing and asynchronous result disposal."""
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


replace('args = p.parse_args()', '''p.add_argument('--shared-replica', action='store_true')
p.add_argument('--dispose-packet', action='store_true')
p.add_argument('--compare-transfers', action='store_true')
args = p.parse_args()''')
replace("        requested_guards = args.replica_guard", """        detach = args.dispose_packet or name.endswith('-dispose')
        name = name.removesuffix('-dispose')
        shared_replica = args.shared_replica or name.endswith('-shared-replica')
        name = name.removesuffix('-shared-replica')
        requested_guards = args.replica_guard""")
replace("            if replica and requested_guards:\n", """            if replica and shared_replica:
                e['GOOSE_NATIVE_SHARED_REPLICA'] = '1'
            if detach:
                e['GOOSE_NATIVE_ASYNC_PACKET_DISPOSE'] = '1'
            if replica and requested_guards:
""")
replace('    modes.extend(f\'install-dual-schedule-', '''    if args.compare_transfers:
        modes.extend(('install-dual-shared-replica', 'install-dual-dispose', 'install-dual-shared-replica-dispose'))
    modes.extend(f'install-dual-schedule-''')
replace('        for cap, nice in args.schedule:', '''        if args.compare_transfers:
            run('audit-second-dual-shared-replica', 8, 'wasm', -1)
        for cap, nice in args.schedule:''')
args.output.write_text(source)
