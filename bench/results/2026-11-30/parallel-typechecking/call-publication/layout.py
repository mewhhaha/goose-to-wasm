"""Derive probe fields from the Goose declarations and emitted C record layout."""
import re
from pathlib import Path

def fields(file, name):
    source = file.read_text()
    body = re.search(rf"^struct {name} \{{(.*?)^\}}", source, re.M | re.S)[1]
    body = re.sub(r"//[^\n]*", "", body)
    return re.findall(r"\b(\w+):\s*(\w+(?:\[>\.\.\]&)?)(?=[ ,\n=])", body)


def native_layout(c, field_list, name):
    refs = {i for i, (_, kind) in enumerate(field_list) if kind.endswith("[>..]&")}
    layouts = []
    types = set(re.findall(r'^typedef GRef (g_t\d+);$', c, re.M))
    for pattern in re.finditer(r"^typedef struct \{([^{}]+)\} (g_t\d+);$", c, re.M):
        items = re.findall(r"(g_t\d+) f(\d+);", pattern[1])
        if len(items) != len(field_list):
            continue
        found = {int(i) for type_id, i in items if type_id in types}
        if refs == found:
            layouts.append(pattern[2])
    assert len(layouts) == 1, (name, len(field_list), refs, layouts)
    return layouts[0], sorted(refs)


c = Path("compiler.c").read_text()
layouts = []
for src, name in [("model", "Program"), ("checker", "Checker")]:
    row = fields(Path(f"selfhost/{src}.goose"), name)
    type_id, refs = native_layout(c, row, name)
    layouts.append(f"typedef {type_id} Delta{name};")
    layouts.append(f"static const size_t delta_{src}[] = {{")
    for i in refs:
        layouts.append(f"    offsetof(Delta{name},f{i}), /* {row[i][0]} */")
    layouts.append("};")
Path("layout.h").write_text("\n".join(layouts) + "\n")

# The stock checker correctly rejects sending these borrowing records across
# a foreign ABI. In the native probe only, replace the two ordinary Goose
# marker wrappers once their checked signatures are emitted.
pattern = re.compile(r"^(G_L\d+ g_t\d+ g_fn\d+\([^\n]+\)) \{\n(.*?)^\}\n#endif", re.M | re.S)
for operation, expected in (("begin", 4), ("end", 5)):
    marker = re.search(rf"^#define g_ext_(\d+) gt_delta_{operation}_marker$", c, re.M)[1]
    declaration = next(m for m in pattern.finditer(c) if f"g_fn{marker}(" in m[2])
    args = re.findall(r"\bg_s\d+\b", declaration[1])
    assert len(args) == expected, (operation, args)
    prefix = "return " if operation == "begin" else ""
    call = ", ".join([f"g_address({s})" for s in args[:2]] + args[2:])
    replacement = f"{declaration[1]} {{\n{prefix}delta_{operation}_native({call});\n}}\n#endif"
    c = c[:declaration.start()] + replacement + c[declaration.end():]
needle = "#if G_IN_UNIT("
first_marker = c.index(" gt_delta_begin_marker\n")
start = c.rfind(needle, 0, first_marker)
assert start >= 0
prototypes = """static int64_t delta_begin_native(void *, void *, int64_t, int64_t);
static void delta_end_native(void *, void *, int64_t, int64_t, int64_t);
"""
with Path("linked.c").open("w") as output:
    output.write(c[:start] + prototypes + c[start:])
    output.write("\n" + Path("layout.h").read_text())
    output.write("\n" + Path("delta.c").read_text())
