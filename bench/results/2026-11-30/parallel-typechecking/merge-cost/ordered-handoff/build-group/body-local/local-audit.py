#!/usr/bin/env python3
"""Compare the ordered compiler's body boundary and report descendant diagnostics."""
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
    """static pid_t build_complete_owner;""",
    """static pid_t build_complete_owner;

static void report_build_tables(GRef p, GRef c) {
    if (!getenv("GOOSE_NATIVE_BUILD_HASH")) return;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        OwnerRows rows = owner_table(p, c, table);
        size_t bytes = (size_t)rows.len * (size_t)rows.width;
        uint64_t hash = UINT64_C(14695981039346656037);
        for (size_t i = 0; i < bytes; ++i)
            hash = (hash ^ rows.data[i]) * UINT64_C(1099511628211);
        fprintf(stderr, "LIVE_BUILD_STATE %zu %" PRId64 " %" PRId64 " %016" PRIx64 "\\n",
                table, rows.len, rows.width, hash);
    }
}""",
)
replace(
    """    if (!added_diagnostics) {
        delta_pack(g_address(p), g_address(c));""",
    """    if (added_diagnostics) {
        OwnerRows errors = owner_table(p, c, T_P_diagnostics);
        OwnerRows text = owner_table(p, c, T_P_messages);
        for (int64_t i = diagnostics; i < errors.len; ++i) {
            const uint8_t *row = owner_row(errors, i, 64);
            int64_t first = cell64(row, 40), count = cell64(row, 48);
            SPARSE_REQUIRE(first >= 0 && count >= 0 && count <= text.len - first);
            char description[481];
            size_t length = (size_t)count > 240 ? 240 : (size_t)count;
            for (size_t j = 0; j < length; ++j) {
                unsigned ch = text.data[first + j];
                description[2*j] = "0123456789abcdef"[ch >> 4];
                description[2*j + 1] = "0123456789abcdef"[ch & 15];
            }
            description[2*length] = 0;
            fprintf(stderr, "LIVE_BUILD_DESC_DIAGNOSTIC %" PRId64 " %s\\n",
                    cell64(row, 0), description);
        }
    } else {
        delta_pack(g_address(p), g_address(c));""",
)
replace(
    """        reap_build_complete_owner();
        return -1;
    }""",
    """        report_build_tables(p, c);
        reap_build_complete_owner();
        return -1;
    }""",
)
replace(
    """    if (lease_mode == 1)
        return delta_begin_native(g_address(p), g_address(c), node, target);""",
    """    if (lease_mode == 1) {
        int64_t mode = delta_begin_native(g_address(p), g_address(c), node, target);
        if (mode == -1 && node == BUILD_ORDERED_CALL && target == BUILD_ORDERED_BODY)
            report_build_tables(p, c);
        return mode;
    }""",
)
args.output.write_text(source)
