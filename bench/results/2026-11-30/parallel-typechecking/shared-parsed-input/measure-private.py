#!/usr/bin/env python3
"""Add parsed-region modes to the existing direct Wasm64 comparison."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


marker = "    'NATIVE_SPLIT': ('split_entry_delta_ns',),"
replace(marker, marker + """
    'NATIVE_CHECK_JOIN': ('check_join_ns',),
    'NATIVE_CHECK_SUFFIX': ('check_suffix_ns',),
    'NATIVE_SPLIT_SETUP': ('split_pool_stop_ns',),
    'NATIVE_CHECK_PREFIX': ('prefix_ns', 'prefix_faults', 'prefix_user_us', 'prefix_sys_us'),
    'NATIVE_PRIVATE_WORKER': ('private_worker_ns', 'private_worker_moves'),
    'NATIVE_PRIVATE_PARSE': ('private_prepare_ns', 'private_parent_ns',
                             'private_bytes', 'private_regions'),""")
marker = """                    setting = {'j': 'GOOSE_NATIVE_WORKER_PARSE_JOBS',"""
replace(marker, """                    setting = {'p': 'GOOSE_NATIVE_PRIVATE_PARSE_REGIONS',
                               'j': 'GOOSE_NATIVE_WORKER_PARSE_JOBS',""")
marker = "                                    b'NATIVE_SNAPSHOT', b'NATIVE_POPULATE', b'NATIVE_SPLIT')):"
replace(marker, """                                    b'NATIVE_SNAPSHOT', b'NATIVE_POPULATE', b'NATIVE_SPLIT',
                                    b'NATIVE_PRIVATE_PARSE', b'NATIVE_PRIVATE_WORKER',
                                    b'NATIVE_CHECK_PREFIX', b'NATIVE_CHECK_JOIN', b'NATIVE_CHECK_SUFFIX',
                                    b'NATIVE_SPLIT_SETUP')):""")
marker = """                assert 'split_entry_delta_ns' in row, (mode, jobs, kind)"""
replace(marker, marker + """
                if schedule.startswith('p'):
                    assert row.get('private_bytes', 0) > 0, (mode, jobs, kind, log[:2200])""")
marker = "                     'populated_pages', 'populated_ranges'):"
replace(marker, "                     'populated_pages', 'populated_ranges', 'private_bytes', 'private_regions', 'private_worker_moves',\n                     'prefix_faults', 'prefix_user_us', 'prefix_sys_us'):")
marker = "    args = cli.parse_args()"
replace(marker, "    cli.add_argument('--join-profile', action='store_true')\n" + marker)
marker = "            switches = env.copy()"
replace(marker, marker + """
            if args.join_profile and mode != 'ordinary':
                switches['GOOSE_NATIVE_JOIN_PROFILE'] = '1'""")
marker = "                assert 'span_ns' in row, (mode, jobs, kind)"
replace(marker, marker + """
                if args.join_profile:
                    assert {'check_join_ns', 'check_suffix_ns'} <= row.keys(), (mode, jobs, kind)""")
args.output.write_text(source)
