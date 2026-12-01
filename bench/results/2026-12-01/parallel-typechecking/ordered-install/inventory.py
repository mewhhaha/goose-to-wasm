#!/usr/bin/env python3
"""Measure state changes at the direct worker's ordered call boundary."""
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


table_keys = re.findall(r"^\s*offsetof\(Delta(Program|Checker),f(\d+)\), /\* (\w+) \*/$", source, re.M)
assert len(table_keys) > 80
table_names = ",\n".join(f'    "{owner}.{field}"' for owner, _, field in table_keys)
scalars = []
for owner, tag in (("Program", "P"), ("Checker", "C")):
    arrays = {f for table_owner, f, _ in table_keys if table_owner == owner}
    fields = re.findall(rf"^#define {tag}_(\w+) (f\d+)$", source, re.M)
    scalars.extend(
        f'    REPORT({tag}, {owner}, {field});'
        for field, offset in fields
        if offset[1:] not in arrays
    )

code = Path(__file__).with_name("inventory.c").read_text()
code = code.replace("TABLE_NAMES", table_names).replace("REPORT_SCALARS", "\n".join(scalars))
point = "static int64_t lease_begin_native(int64_t base, GRef p, GRef c, int64_t node, int64_t target,\n"
replace(point, code + "\n" + point)
point = "        begin_relocation_trace(p, c);"
replace(point, point + "\n        if (getenv(\"GOOSE_NATIVE_DIRECT_INVENTORY\") && allocation_plan_ready)\n            direct_inventory_begin(p, c);")
point = "        if (relocation_ordered) finish_build_journal(p, c);"
replace(point, point + "\n        if (direct_inventory_active) direct_inventory_report(p, c);")
args.output.write_text(source)
