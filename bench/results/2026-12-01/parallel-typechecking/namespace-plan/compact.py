#!/usr/bin/env python3
"""Compact the incoming suffix in its packet-read buffer."""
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


point = "static void stage_allocation_projection(void) {"
replace(point, point + '\n    const bool inplace = getenv("GOOSE_NATIVE_ALLOC_PROJECT_INPLACE") != NULL;')
replace(
    "        uint8_t *rows = malloc(count * width + 1);",
    "        uint8_t *rows = inplace ? raw.data : malloc(count * width + 1);",
)
replace(
    "            memcpy(target, build_append_row(&raw, w), width);",
    """            const uint8_t *incoming = build_append_row(&raw, w);
            if (inplace) SPARSE_REQUIRE(target <= incoming);
            if (target != incoming) memcpy(target, incoming, width);""",
)
replace(
    "        free(raw.data);\n        if (next != map->final)",
    "        if (!inplace) free(raw.data);\n        if (next != map->final)",
)
args.output.write_text(source)
