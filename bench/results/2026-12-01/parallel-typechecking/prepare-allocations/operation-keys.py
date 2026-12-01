#!/usr/bin/env python3
"""Identify generated operations for pooled nominal types present at launch."""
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


needle = "static bool structural_instance_keys;"
replace(needle, needle + "\nstatic bool pooled_operation_keys;")
needle = '    structural_instance_keys = getenv("GOOSE_NATIVE_STRUCTURAL_INSTANCE_KEYS") != NULL;'
replace(needle, needle + """
    pooled_operation_keys = getenv("GOOSE_NATIVE_POOLED_OPERATION_KEYS") != NULL;""")
replace(
    """    if (pool >= (operation                             ? 0
                 : prefix[O_TYPES] < prefix[O_SYMBOLS] ? prefix[O_TYPES]
                                                       : prefix[O_SYMBOLS]) ||
        index >= prefix[O_TYPES]) {""",
    """    bool inherited_pool = pooled_operation_keys && operation && pool >= 0 &&
                          (kind == 8 || kind == 9) && id < prefix[O_TYPES] &&
                          pool < prefix[O_TYPES];
    if ((!inherited_pool && pool >= (operation ? 0 :
            (prefix[O_TYPES] < prefix[O_SYMBOLS] ? prefix[O_TYPES] : prefix[O_SYMBOLS]))) ||
        index >= prefix[O_TYPES]) {""",
)
needle = """    key_add(key, pool);
    key_add(key, index);"""
replace(needle, needle + """
    if (inherited_pool) {
        key_add(key, INT64_MIN + 2);
        key_add(key, id);
    }""")
args.output.write_text(source)
