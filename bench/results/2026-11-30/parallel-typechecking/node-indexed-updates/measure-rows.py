#!/usr/bin/env python3
"""Add packed row counts, storage and timings to the node-write comparison."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


mark = "    'NATIVE_NODE_OVERLAY': ('overlay_pages', 'overlay_flush_ns'),"
replace(mark, mark + "\n    'NATIVE_NODE_ROWS': ('overlay_rows', 'overlay_bytes', 'overlay_flush_ns'),")
mark = "            placement, _, plan = build.partition('-')"
replace(mark, """            if 'indexed' in features:
                switches['GOOSE_NATIVE_NODE_INDEXED_READS'] = '1'
            if 'slot' in features or 'bias' in features:
                switches['GOOSE_NATIVE_NODE_ROWS'] = 'bias' if 'bias' in features else 'slot'
""" + mark)
replace("                                    b'NATIVE_NODE_OVERLAY')):",
        "                                    b'NATIVE_NODE_OVERLAY', b'NATIVE_NODE_ROWS')):")
mark = "                assert row.get('overlay_pages', 0) > 0, (mode, jobs, kind, log[:3200])"
replace(mark, """                span_count = 'overlay_rows' if any(x in features for x in ('slot', 'bias')) else 'overlay_pages'
                assert row.get(span_count, 0) > 0, (mode, jobs, kind, log[:3200])""")
replace("                     'journal_entries', 'journal_changes', 'overlay_pages'):",
        """                     'journal_entries', 'journal_changes', 'overlay_pages',
                     'overlay_rows', 'overlay_bytes'):""")
args.output.write_text(source)
