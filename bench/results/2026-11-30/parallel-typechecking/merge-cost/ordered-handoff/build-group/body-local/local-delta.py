#!/usr/bin/env python3
"""Compare moved checker arrays by logical row within one ordered body lease."""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace("DELTA_LIMIT = 16 * 1024 * 1024", "DELTA_LIMIT = 64 * 1024 * 1024")
replace(
    """    uint64_t high_water, ranges;\n    int mapped;
} DeltaTable;""",
    """    uint64_t high_water, ranges, inherited_bytes;\n    int mapped;
} DeltaTable;""",
)
replace(
    """static int delta_count, delta_parent_mem = -1, delta_compare_pages;""",
    """static int delta_count, delta_parent_mem = -1, delta_compare_pages;
static int delta_reuse_prefix, delta_profile_tables;""",
)
replace(
    """    delta_compare_pages = getenv("GOOSE_DELTA_COMPARE_PAGES") != NULL;""",
    """    delta_compare_pages = getenv("GOOSE_DELTA_COMPARE_PAGES") != NULL;
    delta_reuse_prefix = delta_compare_pages && getenv("GOOSE_DELTA_REUSE_PREFIX");
    delta_profile_tables = getenv("GOOSE_DELTA_PROFILE_TABLES") != NULL;""",
)
replace(
    """static void delta_diff_range(DeltaTable *table, const unsigned char *data, size_t offset,
                             size_t size, size_t old_bytes) {""",
    """static void delta_diff_range(DeltaTable *table, const unsigned char *data,
                             const unsigned char *base, size_t offset, size_t size,
                             size_t old_bytes) {""",
)
replace(
    """        if (!delta_pread(delta_parent_mem, original, bytes, (off_t)(uintptr_t)(data + offset)))""",
    """        if (!delta_pread(delta_parent_mem, original, bytes, (off_t)(uintptr_t)(base + offset)))""",
)
source, count = re.subn(
    r"delta_diff_range\(&?table, data, (?!data,)", lambda m: m[0] + "data, ", source,
)
assert count == 4, count
replace(
    """        size_t at = delta_write_at;
        delta_append(&table, sizeof table);""",
    """        size_t at = delta_write_at;
        uint64_t written = delta_shared->data_bytes;
        delta_append(&table, sizeof table);""",
)
replace(
    """            } else {
                delta_shared->appended_bytes += bytes;
                delta_diff_range(&table, current.data, 0, bytes, 0);
            }
        }
        memcpy((unsigned char *)delta_shared + at, &table, sizeof table);""",
    """            } else if (delta_reuse_prefix && old->array.len && old->table.width == table.width) {
                size_t prior = (size_t)old->array.len * (size_t)table.width;
                table.inherited_bytes = prior < bytes ? prior : bytes;
                delta_shared->appended_bytes += bytes - table.inherited_bytes;
                delta_diff_range(&table, current.data, old->array.data, 0, bytes,
                                 table.inherited_bytes);
            } else {
                delta_shared->appended_bytes += bytes;
                delta_diff_range(&table, current.data, current.data, 0, bytes, 0);
            }
        }
        if (delta_profile_tables && delta_shared->data_bytes != written)
            fprintf(stderr, "LIVE_LOCAL_DELTA_TABLE %zu %" PRId64 " %" PRId64
                    " %" PRIu64 " %" PRIu64 " %d\\n", i, old->array.len, current.len,
                    delta_shared->data_bytes - written, table.inherited_bytes,
                    current.data != old->array.data);
        memcpy((unsigned char *)delta_shared + at, &table, sizeof table);""",
)
replace(
    """        size_t bytes = (size_t)table.count * (size_t)table.width;
        GRegion *region = old->array.region;""",
    """        size_t bytes = (size_t)table.count * (size_t)table.width;
        if (table.inherited_bytes &&
            (table.base_offset < 0 || !old->table.mapped || table.width <= 0 ||
             old->table.width != table.width || table.inherited_bytes > bytes ||
             table.inherited_bytes > (size_t)old->array.len * (size_t)table.width))
            return 0;
        GRegion *region = old->array.region;""",
)
replace(
    """        if (apply && table.base_offset >= 0) data = region->base + table.base_offset;
        uint64_t previous = 0;""",
    """        if (apply && table.base_offset >= 0) {
            data = region->base + table.base_offset;
            if (table.inherited_bytes)
                memmove(data, old->array.data, table.inherited_bytes);
        }
        uint64_t previous = 0;""",
)
args.output.write_text(source)
