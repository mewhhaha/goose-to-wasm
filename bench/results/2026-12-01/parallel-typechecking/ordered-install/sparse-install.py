#!/usr/bin/env python3
"""Skip full-prefix copies when publishing a validated direct packet."""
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


point = "static bool install_direct_rows(GRef p, GRef c, int64_t target) {"
replace(point, Path(__file__).with_name("sparse-install.c").read_text() + "\n" + point)
old = """        if (rows.len)
            memcpy((void *)owner_table(p, c, table).data, rows.data,
                   (size_t)rows.len * (size_t)rows.width);"""
replace(old, """        if (rows.len) {
            uint8_t *into = (uint8_t *)owner_table(p, c, table).data;
            if (sparse) written += direct_copy_changed(table, into, rows, prior);
            else memcpy(into, rows.data, (size_t)rows.len * (size_t)rows.width);
        }""")
replace("    const uint64_t start = delta_ns();\n    for (int table = 0; table < DELTA_TABLES; ++table) {\n        const StateRows rows = direct_rows[table];",
        """    const uint64_t start = delta_ns();
    const bool sparse = getenv("GOOSE_NATIVE_DIRECT_SPARSE") != NULL;
    size_t written = 0;
    for (int table = 0; table < DELTA_TABLES; ++table) {
        const StateRows rows = direct_rows[table];""")
replace('    fprintf(stderr, "LIVE_DIRECT_INSTALLED ',
        '    if (sparse) fprintf(stderr, "LIVE_DIRECT_SPARSE_BYTES %zu\\n", written);\n'
        '    fprintf(stderr, "LIVE_DIRECT_INSTALLED ')
replace("""                prepare_direct_rows(p, c);
                direct_build_indexes(p, c);""",
        """                const uint64_t start = delta_ns();
                prepare_direct_rows(p, c);
                const uint64_t middle = delta_ns();
                direct_build_indexes(p, c);
                fprintf(stderr, "LIVE_DIRECT_PREPARE %" PRIu64 " %" PRIu64 "\\n",
                        middle - start, delta_ns() - middle);""")
args.output.write_text(source)
