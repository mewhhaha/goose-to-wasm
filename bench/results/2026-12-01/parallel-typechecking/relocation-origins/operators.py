#!/usr/bin/env python3
"""Identify otherwise unsupported operations with exact shared-prefix operand descriptors."""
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


point = "static void set_body_key(BodyKey *entry, int64_t function, int64_t specialization, OwnerKey *key, size_t *size) {"
replace(point, Path(__file__).with_name("operators.c").read_text() + "\n" + point)
point = "            type_identity(&key, v, base, cell32(param, 48), 0, true);"
replace(point, """            operation_operand_key(&key, v, base, cell32(param, 48));""")
args.output.write_text(source)
