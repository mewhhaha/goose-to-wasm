"""Add per-table append and transfer counts to the generated scratch probe."""
from pathlib import Path
import re

p = Path("linked.c")
source = p.read_text()
names = re.findall(r"offsetof\(Delta(Program|Checker),f\d+\), /\* (\w+) \*/", source)
assert names
array = "static const char *delta_labels[] = {" + ",".join(f'"{kind}.{field}"' for kind, field in names) + "};\n"
array += '_Static_assert(DELTA_COUNT(delta_labels) == DELTA_TABLES, "probe field count");\n'
source = source.replace("static void delta_pack(void *p, void *c) {", array + "static void delta_pack(void *p, void *c) {")
anchor = """        size_t at = delta_write_at;
        delta_append(&table, sizeof table);"""
assert source.count(anchor) == 1
source = source.replace(anchor, """        uint64_t before_bytes = delta_shared->data_bytes;
        uint64_t before_appended = delta_shared->appended_bytes;
""" + anchor)
anchor = """        memcpy((unsigned char *)delta_shared + at, &table, sizeof table);"""
assert source.count(anchor) == 1
source = source.replace(anchor, """        uint64_t bytes_written = delta_shared->data_bytes - before_bytes;
        uint64_t bytes_appended = delta_shared->appended_bytes - before_appended;
        if (bytes_written > 0) fprintf(stderr, "DELTA_TABLE %s %" PRIu64 " %" PRIu64 "\\n",
                                       delta_labels[i], bytes_written, bytes_appended);
""" + anchor)
Path("profile.c").write_text(source)
