#!/usr/bin/env python3
"""Attribute divergent root lists to the worker allocation and writer."""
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


needle = """static void verify_root_lists(GRef p, GRef c) {"""
replace(needle, """static void trace_root_mismatch(int table, int64_t key, int32_t x, int32_t y,
                                const uint8_t *worker, const uint8_t *ordered,
                                uint32_t *inverse) {
    int64_t local = inverse && inverse[key] ? (int64_t)inverse[key] - 1 : key;
    fprintf(stderr, "LIVE_PREP_ROOT_COHORT %d %" PRId64 " %" PRId64
                    " %d %d %d %d %d %d\\n",
            table, key, local, x, y, worker ? cell32(worker, 0) : 0,
            worker ? cell32(worker, 4) : -1, ordered ? cell32(ordered, 0) : 0,
            ordered ? cell32(ordered, 4) : -1);
}

""" + needle)
needle = """        for (int64_t k = 0; k < a.len; ++k) {
            int32_t x = cell32(a.data + k * 4, 0), y = cell32(owner_row(b, k, 4), 0);"""
replace(needle, """        uint32_t *inverse = NULL;
        if (prepare_report_differences && indexes[i] == T_C_root_nodes) {
            inverse = calloc((size_t)a.len, sizeof *inverse);
            SPARSE_REQUIRE(inverse);
            const OwnedMap *map = &native_maps[O_NODES];
            SPARSE_REQUIRE(map->wlen <= UINT32_MAX);
            for (int64_t j = map->first; j < map->wlen; ++j) {
                int64_t target = map->alias[j - map->first];
                if (target >= 0 && target < a.len) inverse[target] = (uint32_t)j + 1;
            }
        }
        for (int64_t k = 0; k < a.len; ++k) {
            int32_t x = cell32(a.data + k * 4, 0), y = cell32(owner_row(b, k, 4), 0);
            const int32_t original_x = x, original_y = y;""")
needle = """            if (x != -1 || y != -1) {
                fprintf(stderr, "LIVE_ORDERED_ROOT_MISMATCH"""
replace(needle, """            if (x != -1 || y != -1) {
                if (prepare_report_differences) {
                    const uint8_t *left = original_x < 0 ? NULL :
                        projected.data + (size_t)original_x * 16;
                    const uint8_t *right = original_y < 0 ? NULL :
                        owner_row(ordered, original_y, 16);
                    trace_root_mismatch(indexes[i], k, original_x, original_y,
                                        left, right, inverse);
                    continue;
                }
                fprintf(stderr, "LIVE_ORDERED_ROOT_MISMATCH""")
needle = """        }
    }
    fprintf(stderr, "LIVE_ORDERED_ROOTS_VERIFIED"""
replace(needle, """        }
        free(inverse);
    }
    if (prepare_report_differences) return;
    fprintf(stderr, "LIVE_ORDERED_ROOTS_VERIFIED""")
needle = """    if (value != -4827 && value != -3322 && value != -24989 &&
        value != 362357 && value != 877981)
        return;"""
replace(needle, """    if (value != -4827 && value != -3322 && value != -24989 &&
        value != 362357 && value != 877981) {
        if (value < 1250000 || head < 0) return;
        OwnerRows roots = prepare_roots(c);
        const uint8_t *first = owner_row(roots, head, 16);
        const int32_t owner = cell32(first, 0), root = cell32(first, 4);
        if (owner != -4827 && owner != -3322 &&
            root != 3116 && root != 4765 && root != 789 &&
            root != 3417 && root != 3329) return;
    }""")
args.output.write_text(source)
