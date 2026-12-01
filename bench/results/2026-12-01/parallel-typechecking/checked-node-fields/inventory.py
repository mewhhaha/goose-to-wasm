"""Count changed fields and pages in the live Blot2 node rows."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(original, replacement):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, replacement, 1)


replace("static void node_rows_flush(void) {", """/* The generated Node has two eight-byte fields and twelve four-byte
   fields. Count a page once across all changed rows for each field. */
typedef struct {
    size_t fields[14], pages[14], last_page[14];
    size_t shapes[1 << 14];
} NodeColumnInventory;

static void tally_node_columns(NodeColumnInventory *inventory, size_t row,
                               const uint8_t *before, const uint8_t *after) {
    unsigned shape = 0;
    for (size_t field = 0; field < 14; ++field) {
        size_t width = field < 2 ? 8 : 4;
        size_t start = field < 2 ? field * 8 : field * 4 + 8;
        if (!memcmp(before + start, after + start, width)) continue;
        inventory->fields[field]++;
        size_t page = row / (native_page / 64) + 1;
        if (inventory->last_page[field] != page) {
            inventory->pages[field]++;
            inventory->last_page[field] = page;
        }
        shape |= 1U << field;
    }
    inventory->shapes[shape]++;
}

static void report_node_columns(const NodeColumnInventory *inventory, char role) {
    for (size_t field = 0; field < 14; ++field)
        fprintf(stderr, "LIVE_COLUMN_FIELDS %c %zu %zu %zu\\n",
                role, field, inventory->fields[field], inventory->pages[field]);
    for (size_t shape = 1; shape < (1U << 14); ++shape) {
        if (inventory->shapes[shape])
            fprintf(stderr, "LIVE_COLUMN_SHAPE %c %zu %zu\\n",
                    role, shape, inventory->shapes[shape]);
    }
}

static void node_rows_flush(void) {""")
replace("    size_t changed = 0;\n    for (size_t word = 0; word < node_rows.bytes / 4096; ++word) {",
        "    size_t changed = 0;\n    NodeColumnInventory inventory = {0};\n"
        "    for (size_t word = 0; word < node_rows.bytes / 4096; ++word) {")
replace("            if (memcmp(before, after, 64)) {\n                memcpy(before, after, 64);",
        "            if (memcmp(before, after, 64)) {\n"
        "                tally_node_columns(&inventory, row, before, after);\n"
        "                memcpy(before, after, 64);")
replace("    node_rows.count = 0;\n}", "    node_rows.count = 0;\n    report_node_columns(&inventory, 'P');\n}")
replace("    size_t initial = diff->count;\n    for (size_t word = 0; word < node_rows.bytes / 4096; ++word) {",
        "    size_t initial = diff->count;\n    NodeColumnInventory inventory = {0};\n"
        "    for (size_t word = 0; word < node_rows.bytes / 4096; ++word) {")
replace("            if (memcmp(original, current, 64) == 0) continue;\n            sparse_copy(&row, sizeof row);",
        "            if (memcmp(original, current, 64) == 0) continue;\n"
        "            tally_node_columns(&inventory, row, original, current);\n"
        "            sparse_copy(&row, sizeof row);")
replace('    fprintf(stderr, "LIVE_BODY_ROWS_PACK %zu %zu %" PRIu64 "\\n",',
        '    report_node_columns(&inventory, \'W\');\n'
        '    fprintf(stderr, "LIVE_BODY_ROWS_PACK %zu %zu %" PRIu64 "\\n",')
args.output.write_text(source)
