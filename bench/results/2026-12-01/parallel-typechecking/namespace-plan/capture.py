#!/usr/bin/env python3
"""Reuse the paused-parent read when publishing inherited node baselines."""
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


point = "static void save_build_node_base(uint64_t offset, size_t size);"
replace(point, point + """
static int delta_keep_node_base;
static void capture_build_node_base(const uint8_t *rows, size_t size);""")
point = "    unsigned char original[65536];\n    size_t changed = SIZE_MAX;"
replace(point, point + """
    const int retain = delta_keep_node_base && delta_build_tag_rows && delta_packet_table == 4;""")
point = "            if (memcmp(data + offset + at, original + at, n) != 0) {"
replace(point, point + "\n                if (retain) capture_build_node_base(original + at, n);")
point = "                SPARSE_REQUIRE(build_node_base != MAP_FAILED);"
replace(point, point + """
                delta_keep_node_base = getenv("GOOSE_NATIVE_ALLOC_RETAIN_NODE_BASE") != NULL;""")
point = "static void save_build_node_base(uint64_t offset, size_t size) {"
replace(point, """static size_t build_base_bytes, build_base_calls;

static void capture_build_node_base(const uint8_t *rows, size_t size) {
    SPARSE_REQUIRE(size == sizeof(LiveNode) && build_base_bytes <= DELTA_LIMIT - size);
    memcpy(build_node_base + build_base_bytes, rows, size);
    build_base_bytes += size;
}

""" + point)
mark = "    SPARSE_REQUIRE(build_tags_written <= (DELTA_LIMIT - size) / sizeof(LiveNode));"
replace(mark, mark + """
    const size_t start = build_tags_written * sizeof(LiveNode);
    build_base_calls++;
    if (delta_keep_node_base) {
        SPARSE_REQUIRE(build_base_bytes == start + size);
        return;
    }
    build_base_bytes += size;""")
point = """        delta_pack(g_address(p), g_address(c));
        if (build_share) {"""
replace(point, """        delta_pack(g_address(p), g_address(c));
        if (build_node_base)
            fprintf(stderr, "LIVE_BUILD_NODE_BASE %d %zu %zu\\n",
                    delta_keep_node_base, build_base_bytes, delta_keep_node_base ? 0 : build_base_calls);
        if (build_share) {""")
args.output.write_text(source)
