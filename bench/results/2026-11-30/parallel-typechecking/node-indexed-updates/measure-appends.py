#!/usr/bin/env python3
"""Compare ordinary packets with directly shared worker appends."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


mark = "FIELDS = {"
replace(mark, mark + "\n    'LIVE_SHARED_APPEND': ('shared_bytes', 'tail_bytes'),")
replace("""                if mode in ('fast', 'trial-fast', 'direct'):
                    switches['GOOSE_NATIVE_STATE_FAST'] = '1'
                if mode == 'direct':
                    switches['GOOSE_NATIVE_TRACE_DIRECT'] = '1'""", '''                switches['GOOSE_NATIVE_STATE_FAST'] = '1'
                switches['GOOSE_NATIVE_TRACE_DIRECT'] = '1'
                storage = mode.removeprefix('trial-')
                if storage in ('nodes', 'wide'):
                    switches['GOOSE_NATIVE_SHARED_APPEND'] = storage''')
mark = "                row['packet_to_demand_ns'] = parsed['packet']['packet_ready_minus_demand_ns']"
replace(mark, mark + '''
                packet = parsed['packet']
                for k in ('bytes', 'worker_ns', 'pack_ns', 'launch_ns', 'protection_ns'):
                    row[k] = packet[k]
                if mode.removeprefix('trial-') in ('nodes', 'wide'):
                    assert row.get('shared_bytes', 0) > 0, (mode, log[:2800])
                row['logical_bytes'] = row['bytes'] + row.get('shared_bytes', 0)''')
replace("            elif mode in ('install', 'fast', 'direct'):",
        "            elif mode != 'ordinary':")
before = source.index("        arms = [('ordinary', 'early')")
after = source.index("        for rep in range(args.rounds):", before)
source = source[:before] + "        arms = [(mode, 'early') for mode in ('ordinary', 'direct', 'nodes', 'wide')]\n" + source[after:]
before = source.index("        if not args.no_proof:")
after = source.index("    result['load_end']", before)
source = source[:before] + '''        if not args.no_proof:
            for mode in ('nodes', 'wide'):
                run('trial-' + mode, 'early', 8, 'wasm', -1)
                for jobs in (1, 4, 8):
                    if jobs != 8 or not args.rounds:
                        run(mode, 'early', jobs, 'wasm', -1)
                    run(mode, 'early', jobs, 'ir', -1)
''' + source[after:]
mark = "        summary[key]['paired_wall_change'] = statistics.median("
replace(mark, '''        for field in ('bytes', 'logical_bytes', 'shared_bytes', 'tail_bytes'):
            if field in rows[0]:
                summary[key][field] = statistics.median(r[field] for r in rows)
''' + mark)
source = source.replace("    cli.add_argument('--fast', action='store_true')\n", '')
source = source.replace("    cli.add_argument('--direct', action='store_true')\n", '')
args.output.write_text(source)
