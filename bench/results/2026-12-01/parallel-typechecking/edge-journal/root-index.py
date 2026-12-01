#!/usr/bin/env python3
"""Project root head indexes using changed values and the launch snapshots."""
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


point = "static void capture_build_node_base(const uint8_t *rows, size_t size);"
replace(point, point + """
static void capture_root_index_base(size_t table, uint64_t offset, const uint8_t *before,
                                    const uint8_t *after, size_t size);""")
point = """                if (retain) capture_build_node_base(original + at, n);
                if (changed == SIZE_MAX) changed = offset + at;"""
replace(point, """                if (retain) capture_build_node_base(original + at, n);
                if (delta_build_tag_rows)
                    capture_root_index_base(delta_packet_table, offset + at, original + at,
                                            data + offset + at, n);
                if (changed == SIZE_MAX) changed = offset + at;""")
point = "enum { DIRECT_CALL_LIMIT = 32768 };"
replace(point, point + """
enum { ROOT_INDEX_LIMIT = 32768 };
typedef struct { int32_t table, index, before, after; } RootIndexChange;""")
point = "    OwnedSite direct_calls[DIRECT_CALL_LIMIT];"
replace(point, point + """
    bool root_index_audit, root_index_overflow;
    int64_t worker_root_index_ends[2];
    size_t root_index_changes;
    RootIndexChange root_index_patch[ROOT_INDEX_LIMIT];""")
point = "static BuildPacketMeta *build_meta;"
replace(point, point + """

static void capture_root_index_base(size_t table, uint64_t offset, const uint8_t *before,
                                    const uint8_t *after, size_t size) {
    if ((table != T_C_root_nodes && table != T_C_root_symbols) || !build_meta ||
        !build_meta->root_index_audit || build_meta->root_index_overflow) return;
    if (offset % 4 || size % 4 || (offset + size) / 4 > INT32_MAX) {
        build_meta->root_index_overflow = true;
        return;
    }
    for (size_t i = 0; i < size; i += 4) {
        const int32_t x = cell32(before, i), y = cell32(after, i);
        if (x == y) continue;
        if (build_meta->root_index_changes == ROOT_INDEX_LIMIT) {
            build_meta->root_index_overflow = true;
            return;
        }
        build_meta->root_index_patch[build_meta->root_index_changes++] =
            (RootIndexChange){(int32_t)table, (int32_t)((offset + i) / 4), x, y};
    }
}""")
point = """        build_meta->direct_call_record = getenv("GOOSE_NATIVE_DIRECT_EDGE_JOURNAL") != NULL;"""
replace(point, point + """
        build_meta->root_index_audit = getenv("GOOSE_NATIVE_ROOT_INDEX_AUDIT") != NULL;""")
point = """    if (direct_build_mode && build_meta)
        build_meta->worker_needs = owner_table(p, c, T_C_needs).len;"""
replace(point, """    if (direct_build_mode && build_meta) {
        build_meta->worker_needs = owner_table(p, c, T_C_needs).len;
        if (build_meta->root_index_audit) {
            build_meta->worker_root_index_ends[0] = owner_table(p, c, T_C_root_nodes).len;
            build_meta->worker_root_index_ends[1] = owner_table(p, c, T_C_root_symbols).len;
        }
    }""")
point = "static void audit_plain_projections(GRef p, GRef c) {"
replace(point, Path(__file__).with_name("root-index.c").read_text() + "\n" + point +
        "\n    audit_build_root_indexes(p, c);")
point = """            if (!memcmp(a, b, compared)) continue;
            differing++;
            for (size_t off = 0; off < compared; ++off) changed[off] += a[off] != b[off];"""
replace(point, """            if (!memcmp(a, b, compared)) continue;
            differing++;
            if (domain == O_ROOTS && differing <= 6 && getenv("GOOSE_NATIVE_ROOT_INDEX_AUDIT"))
                fprintf(stderr, "LIVE_DIRECT_ROOT_ROW %" PRId64 " %" PRId32
                        " %" PRId32 " %" PRId32 " %" PRId32 " %" PRId32 "\\n",
                        id, cell32(a, 0), cell32(a, 4), cell32(a, 8), cell32(a, 12), cell32(b, 12));
            for (size_t off = 0; off < compared; ++off) changed[off] += a[off] != b[off];""")
point = "    stage_build_lists(p, c);"
replace(point, point + "\n    stage_build_root_indexes(p, c);")
args.output.write_text(source)
