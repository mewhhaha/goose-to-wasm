#!/usr/bin/env python3
"""Audit the worker and coordinator changes to inherited node rows."""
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


mark = "static void note_build_node_rows(const unsigned char *data, size_t size);"
replace(mark, mark + "\nstatic void save_build_node_base(uint64_t offset, size_t size);")
replace(
    "    if (delta_build_tag_rows && delta_packet_table == 4) note_build_node_rows(data + offset, size);",
    """    if (delta_build_tag_rows && delta_packet_table == 4) {
        save_build_node_base(offset, size);
        note_build_node_rows(data + offset, size);
    }""",
)
mark = "static uint8_t *build_node_tags, *build_tail_tags;"
replace(mark, mark + "\nstatic uint8_t *build_node_base;")
mark = "            SPARSE_REQUIRE(build_tail_tags != MAP_FAILED);"
replace(mark, mark + """
            if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_PREFIX")) {
                build_node_base = mmap(NULL, DELTA_LIMIT, PROT_READ | PROT_WRITE,
                                       MAP_SHARED | MAP_ANONYMOUS, -1, 0);
                SPARSE_REQUIRE(build_node_base != MAP_FAILED);
            }""")
mark = "static bool plan_build_ids(GRef p, GRef c) {"
replace(mark, Path(__file__).with_name("prefix.c").read_text() + "\n" + mark)
mark = '    if (getenv("GOOSE_NATIVE_ALLOC_PROJECT_ROWS")) stage_allocation_projection();'
replace(mark, mark + "\n    if (build_node_base) stage_node_patches(p, c);")
mark = "    audit_allocation_projection(p, c);"
replace(mark, mark + "\n    audit_node_patches(p, c);")
args.output.write_text(source)
