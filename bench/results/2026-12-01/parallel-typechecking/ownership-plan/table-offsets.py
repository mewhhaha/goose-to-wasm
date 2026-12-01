#!/usr/bin/env python3
"""Index worker tables once and read fully file-backed rows directly."""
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


replace(
    """static void note_build_node_rows(const unsigned char *data, size_t size);""",
    """static void note_build_node_rows(const unsigned char *data, size_t size);
static void note_build_table_offset(size_t table, size_t offset);""",
)
replace(
    """        delta_packet_table = i;
        size_t at = delta_write_at;""",
    """        delta_packet_table = i;
        size_t at = delta_write_at;
        if (delta_build_tag_rows) note_build_table_offset(i, at);""",
)
replace(
    """    uint64_t ready_ns;
} BuildPacketMeta;""",
    """    uint64_t ready_ns;
    uint64_t table_offset[DELTA_TABLES];
} BuildPacketMeta;""",
)
replace(
    """static void note_build_node_rows(const unsigned char *data, size_t size) {""",
    """static void note_build_table_offset(size_t table, size_t offset) {
    build_meta->table_offset[table] = offset;
}

static void note_build_node_rows(const unsigned char *data, size_t size) {""",
)
replace(
    """static bool build_read_worker_row(int table, int64_t id, unsigned char *out, size_t width) {
    const unsigned char *packet = (const unsigned char *)build_packet;
    const uint64_t length = build_packet->size;
    size_t cursor = sizeof *build_packet + sizeof(DeltaProgram) + sizeof(DeltaChecker);
    for (int i = 0; i <= table; ++i) {""",
    """static bool build_indexed_rows;

static bool build_read_worker_row(int table, int64_t id, unsigned char *out, size_t width) {
    const unsigned char *packet = (const unsigned char *)build_packet;
    const uint64_t length = build_packet->size;
    const size_t start = sizeof *build_packet + sizeof(DeltaProgram) + sizeof(DeltaChecker);
    size_t cursor = start;
    int first_table = 0;
    if (build_indexed_rows && build_meta->table_offset[table] >= start) {
        cursor = build_meta->table_offset[table];
        first_table = table;
    }
    for (int i = first_table; i <= table; ++i) {""",
)
replace(
    """        size_t copied = 0;
        uint64_t first = (uint64_t)id * width, end = first + width;
        for (uint64_t r = 0; r < header.ranges; ++r) {""",
    """        size_t copied = 0;
        uint64_t first = (uint64_t)id * width, end = first + width;
        if (build_indexed_rows && i == table && header.shared_tail) {
            const BodyTail *file = &build_meta->tails[table];
            if (first >= file->first && end - file->first <= header.shared_tail)
                return delta_pread(delta_prepared_tail_fd, out, width,
                                   (off_t)(file->offset + first - file->first)) != 0;
        }
        for (uint64_t r = 0; r < header.ranges; ++r) {""",
)
# The planner uses the row reader before the ordered comparison invokes it.
replace(
    """static bool refine_allocation_nodes(GRef p, GRef c);

static bool plan_build_ids""",
    """static bool refine_allocation_nodes(GRef p, GRef c);
static bool build_indexed_rows;

static bool plan_build_ids""",
)
replace("\nstatic bool build_indexed_rows;\n\nstatic bool build_read_worker_row", "\nstatic bool build_read_worker_row")
replace(
    """    if (getenv("GOOSE_NATIVE_ALLOC_REUSE") && build_compare_appends)
        refine_allocation_nodes(p, c);""",
    """    build_indexed_rows = getenv("GOOSE_NATIVE_ALLOC_INDEXED_ROWS") != NULL;
    if (getenv("GOOSE_NATIVE_ALLOC_REUSE") && build_compare_appends)
        refine_allocation_nodes(p, c);""",
)
args.output.write_text(source)
