#!/usr/bin/env python3
"""Retain complete launch and worker rows for durable prefix writes."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


point = "static void delta_diff_range(DeltaTable *table, const unsigned char *data,"
replace(point, """static void capture_direct_prefix(int, const uint8_t *, const uint8_t *,
                                  size_t, size_t, int64_t, int64_t);
""" + point)
point = "                if (retain) capture_build_node_base(original + at, n);"
replace(point, point + """
                if (delta_build_tag_rows)
                    capture_direct_prefix(delta_packet_table, data, base, offset + at,
                                          n, table->count, table->width);""")
point = "    RootAction root_actions[ROOT_ACTION_LIMIT];"
replace(point, point + """
    bool prefix_record, prefix_overflow;
    size_t prefix_bytes;
    uint8_t prefix_data[4 * 1024 * 1024];""")
point = '        build_meta->root_action_record = getenv("GOOSE_NATIVE_ROOT_ACTION_JOURNAL") != NULL;'
replace(point, point + '\n        build_meta->prefix_record = getenv("GOOSE_NATIVE_DIRECT_PREFIX") != NULL;')
point = "static bool direct_inventory_active;"
replace(point, Path(__file__).with_name("prefix.c").read_text() + "\n" + point)
args.output.write_text(source)
