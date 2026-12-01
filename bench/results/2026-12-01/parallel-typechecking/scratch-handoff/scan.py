#!/usr/bin/env python3
"""Attribute checkpoint page sampling to the individual checker tables."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

point = "        uint64_t written = delta_shared->data_bytes;\n        delta_append(&table, sizeof table);"
assert source.count(point) == 1
source = source.replace(point, """        uint64_t written = delta_shared->data_bytes;
        uint64_t sampled = delta_shared->sampled_bytes;
        uint64_t began = delta_profile_tables ? delta_ns() : 0;
        delta_append(&table, sizeof table);""")
point = "        if (delta_profile_tables && (delta_shared->data_bytes != written || table.shared_tail))"
assert source.count(point) == 1
source = source.replace(point, """        if (delta_profile_tables && delta_shared->sampled_bytes != sampled)
            fprintf(stderr, "LIVE_BUILD_TABLE_SCAN %zu %" PRIu64 " %" PRIu64
                    " %" PRIu64 " %d %" PRIu64 "\\n", i, delta_shared->sampled_bytes - sampled,
                    delta_shared->data_bytes - written, table.shared_tail,
                    current.data != old->array.data, delta_ns() - began);
""" + point)
args.output.write_text(source)
