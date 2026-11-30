#!/usr/bin/env python3
"""Select the worker's node journal and coordinator's private node pages."""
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


marker = "    'NATIVE_CHECK_JOIN': ('check_join_ns',),"
replace(marker, marker + """
    'NATIVE_NODE_JOURNAL': ('journal_entries', 'journal_changes'),
    'NATIVE_NODE_OVERLAY': ('overlay_pages', 'overlay_flush_ns'),""")
marker = "            placement, _, plan = mode.removeprefix('trial-').partition('-')"
replace(marker, """            build, *features = mode.removeprefix('trial-').split('+')
            if 'journal' in features or 'jaudit' in features:
                switches['GOOSE_NATIVE_NODE_JOURNAL'] = 'audit' if 'jaudit' in features else 'on'
            if 'overlay' in features or 'oaudit' in features:
                switches['GOOSE_NATIVE_NODE_OVERLAY'] = 'audit' if 'oaudit' in features else 'on'
            if 'early' in features:
                switches['GOOSE_NATIVE_NODE_OVERLAY_EARLY'] = '1'
            if 'dir' in features:
                switches['GOOSE_NATIVE_NODE_DIRECTORY'] = '1'
            placement, _, plan = build.partition('-')""")
marker = "                                    b'NATIVE_SPLIT_SETUP')):"
replace(marker, """                                    b'NATIVE_SPLIT_SETUP', b'NATIVE_NODE_JOURNAL',
                                    b'NATIVE_NODE_OVERLAY')):""")
marker = "            parsed, warnings = util['parse'](b''.join(remaining))"
replace(marker, marker + """
            if 'journal' in features or 'jaudit' in features:
                assert row.get('journal_changes', 0) > 0, (mode, jobs, kind, log[:3200])
            if 'overlay' in features or 'oaudit' in features:
                assert row.get('overlay_pages', 0) > 0, (mode, jobs, kind, log[:3200])""")
marker = "                     'prefix_faults', 'prefix_user_us', 'prefix_sys_us'):"
replace(marker, """                     'prefix_faults', 'prefix_user_us', 'prefix_sys_us',
                     'journal_entries', 'journal_changes', 'overlay_pages'):""")
args.output.write_text(source)
