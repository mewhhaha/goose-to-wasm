"""Install immutable input rows and private checked attributes in the native checker."""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(original, replacement):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, replacement, 1)


def rewrite(pattern, change, count):
    global source
    source, found = re.subn(pattern, change, source, flags=re.M)
    assert found == count, (pattern, found, count)


first = source.index("/* Canonical addresses remain stable.")
end = source.index("static GS_INLINE g_t4 g_load_4(", first)
source = source[:first] + Path(__file__).with_name("columns-access.c").read_text() + "\n" + source[end:]

# The generated direct stores use simple assignment of a complete field.
fields = {1: 0, 10: 1, 11: 2, 12: 3}
access = r"\(\((const )?g_t17\*\)node_(overlay_read|write_ptr)\((g_[sv]\d+)\)\)->f(\d+)"


def access_field(match):
    qualifier, operation, ref, index = match.groups()
    index = int(index)
    attribute = fields.get(index, -1)
    width = "g_t5" if index < 2 else "g_t4"
    shift = index * 8 if index < 2 else index * 4 + 8
    field = "node_read_field" if operation == "overlay_read" else "node_write_field"
    assert (qualifier is not None) == (operation == "overlay_read")
    if operation == "write_ptr":
        assert source[match.end():].lstrip().startswith("="), match[0]
    return f"(*({qualifier or ''}{width}*){field}({ref},{shift},{attribute}))"


source, count = re.subn(access, access_field, source)
print(f"Separated {count} direct field accesses")
remaining = re.findall(r"\(\((?:const )?g_t17\*\)node_(?:overlay_read|write_ptr)\(", source)
assert count > 2000 and not remaining, (count, len(remaining))

rewrite(r"^(static GS_INLINE g_t17 node_g_load(?:_nn)?_17\(GRef p\) \{).*?(node_overlay_read\((.*?)\),sizeof v\); return v;\})$",
        lambda m: m[1] + f"return node_read_value({m[3]});}}", 2)
for kind, width in ((4, 4), (5, 8)):
    for operation, hook, new in (("load", "node_overlay_read", "node_read_scalar"),
                                 ("store", "node_write_ptr", "node_write_scalar")):
        line = rf"^(static GS_INLINE [^\n]*node_g_{operation}(?:_nn)?_{kind}\(.*?){hook}\((g_ref\(g_address\(p\)\)|p)\)([^\n]+)$"
        rewrite(line, lambda m: f"{m[1]}{new}({m[2]},{width}){m[3]}", 2)

replace("    node_rows.slots = calloc(bytes >> 6, sizeof *node_rows.slots);",
        "    SPARSE_REQUIRE((bytes >> 6) < NODE_ROW_COPY);\n"
        "    node_rows.attributes = mmap(NULL, (bytes >> 6) * sizeof *node_rows.attributes,\n"
        "                                PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);\n"
        "    SPARSE_REQUIRE(node_rows.attributes != MAP_FAILED);\n"
        "    node_rows.slots = calloc(bytes >> 6, sizeof *node_rows.slots);")
replace("            const uint8_t *after = node_overlay_read(g_ref(before));",
        "            g_t17 value = node_read_value(g_ref(before));\n"
        "            const uint8_t *after = (const uint8_t *)&value;")
replace("    SPARSE_REQUIRE(munmap(node_rows.rows, node_rows.bytes) == 0);",
        "    SPARSE_REQUIRE(munmap(node_rows.attributes, (node_rows.bytes >> 6) * sizeof *node_rows.attributes) == 0);\n"
        "    SPARSE_REQUIRE(munmap(node_rows.rows, node_rows.bytes) == 0);")
replace("    node_rows.count = 0;\n}", "    fprintf(stderr, \"LIVE_NODE_COLUMNS P %zu %zu %zu\\n\",\n"
        "            changed, node_rows.count, node_rows.publications);\n"
        "    node_rows.count = node_rows.publications = 0;\n}")
replace("            const uint8_t *current = node_overlay_read(g_ref(original));",
        "            g_t17 value = node_read_value(g_ref(original));\n"
        "            const uint8_t *current = (const uint8_t *)&value;")
replace('    fprintf(stderr, "LIVE_BODY_ROWS_PACK %zu %zu %" PRIu64 "\\n",',
        '    fprintf(stderr, "LIVE_NODE_COLUMNS W %zu %zu %zu\\n", diff->count - initial,\n'
        '            __atomic_load_n(&node_rows.count, __ATOMIC_RELAXED),\n'
        '            __atomic_load_n(&node_rows.publications, __ATOMIC_RELAXED));\n'
        '    fprintf(stderr, "LIVE_BODY_ROWS_PACK %zu %zu %" PRIu64 "\\n",')
replace("static void native_finish(GRef p_ref, GRef c_ref) {",
        "static void native_finish(GRef p_ref, GRef c_ref) {\n"
        "    if (node_rows.bytes) node_rows.publishing = true;")
# Projection counters are read by the node packer while sibling lanes can
# project auxiliary row views. Make every concurrent access atomic.
replace("(uint32_t)++node_rows.count", "(uint32_t)__atomic_add_fetch(&node_rows.count, 1, __ATOMIC_RELAXED)")
replace("        ++node_rows.publications;", "        __atomic_add_fetch(&node_rows.publications, 1, __ATOMIC_RELAXED);")
args.output.write_text(source)
