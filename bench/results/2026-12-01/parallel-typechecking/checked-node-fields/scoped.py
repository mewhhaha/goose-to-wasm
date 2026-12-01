"""Use separate checker code only while node attributes are private."""
import argparse
from collections import defaultdict, deque
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("ordinary", type=Path)
parser.add_argument("columns", type=Path)
parser.add_argument("output", type=Path)
scope = parser.add_mutually_exclusive_group()
scope.add_argument("--coordinator-entry", action="store_true")
scope.add_argument("--retain-at-return", action="store_true", help="reproduce the rejected boundary")
args = parser.parse_args()
source = args.columns.read_text()
ordinary = args.ordinary.read_text()
definition = re.compile(r"^G_L\d+\s+[^\n]+\s+g_fn(\d+)\([^\n]*\) \{$", re.M)
reference = re.compile(r"\bg_fn(\d+)\b")
runtime = "#define LEASE_CONTEXT(X)"


def definitions(code):
    result = {}
    for match in definition.finditer(code, 0, code.index(runtime)):
        end = code.index("\n#endif", match.end())
        function = code[match.start():end]
        assert re.search(r"\n\}(?:\n#undef [^\n]+)*$", function.rstrip()), match[1]
        result[match[1]] = (match.start(), end, function)
    return result


old = definitions(ordinary)
current = definitions(source)
assert old.keys() == current.keys()
parents = defaultdict(set)
changed = set()
for number, (_, _, body) in current.items():
    if old[number][2] != body:
        changed.add(number)
    for callee in reference.findall(body[body.index("{") + 1:]):
        parents[callee].add(number)
pending = deque(changed)
cloned = changed.copy()
while pending:
    for caller in parents[pending.popleft()]:
        if caller not in cloned:
            cloned.add(caller)
            pending.append(caller)
# Only compiled bodies reachable with private nodes need a second entry.
roots = set(reference.findall(source[source.index(runtime):])) | {"145270"}
reachable = set(roots)
pending = deque(roots)
while pending:
    number = pending.popleft()
    if number not in current:
        continue
    for callee in reference.findall(current[number][2]):
        if callee not in reachable:
            reachable.add(callee)
            pending.append(callee)
cloned &= reachable
assert changed <= cloned and "145270" in cloned, sorted(changed - cloned)


def private_ref(match):
    return "g_column_fn" + match[1] if match[1] in cloned else match[0]


prototypes, bodies, restored = [], [], []
cursor = 0
for number, (start, end, body) in current.items():
    if number not in changed:
        continue
    restored.extend((source[cursor:start], old[number][2]))
    cursor = end
restored.append(source[cursor:])
source = "".join(restored)
for number, (_, _, body) in current.items():
    if number not in cloned:
        continue
    alternate = reference.sub(private_ref, body)
    alternate = re.sub(r"^G_L\d+ ", "static ", alternate, count=1)
    prototypes.append(alternate.split(" {", 1)[0] + ";")
    bodies.append(alternate)

head, tail = source.split(runtime, 1)


def runtime_ref(match):
    if match[1] in cloned:
        return f"(node_rows.bytes ? g_column_fn{match[1]} : {match[0]})"
    return match[0]


tail = reference.sub(runtime_ref, tail)
tail, calls = re.subn(r"\bcheck\(base, p, c, ", "node_check_callback(check)(base, p, c, ", tail)
assert calls == 10, calls
chooser = """
static GS_INLINE LeaseCheck node_check_callback(LeaseCheck original) {
    return node_rows.bytes ? g_column_fn145270 : original;
}
"""
source = head + "\n".join(prototypes + bodies) + chooser + "\n" + runtime + tail


def replace(original, replacement):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, replacement, 1)


# A generic reinterpretation crossing an attribute uses a stable full row.
replace("if (attribute < 0 && shift < 16 && shift + width > 8) return node_overlay_read(ref);",
        "if (attribute < 0 && ((shift < 16 && shift + width > 8) ||\n"
        "                          (shift < 60 && shift + width > 48))) return node_overlay_read(ref);")
replace("            node_rows.count, diff->count - initial, delta_ns() - start);",
        "            __atomic_load_n(&node_rows.count, __ATOMIC_RELAXED),\n"
        "            diff->count - initial, delta_ns() - start);")
# The coordinator can apply annotation-only rows directly up to the join.
replace("""            g_t17 value = node_read_value(g_ref(before));
            const uint8_t *after = (const uint8_t *)&value;
            if (memcmp(before, after, 64)) {
                memcpy(before, after, 64);
                ++changed;
            }""", """            uint32_t slot = node_rows.slots[row];
            if (slot & NODE_ROW_COPY) {
                const uint8_t *after = node_row_copy(slot);
                if (memcmp(before, after, 64) == 0) continue;
                memcpy(before, after, 64);
            } else {
                node_apply_attributes((g_t17 *)before, row, slot);
            }
            ++changed;""")
# The ordered caller resumes an existing ordinary frame when the launched
# predecessor returns. Commit its private fields before returning to that
# frame. The worker's separate checker remains active to its own seal.
if args.coordinator_entry:
    # Enter the alternate graph before there are live enclosing checker
    # frames. The demand seam can now commit after those frames' writes.
    signature = old["145270"][2].split(" {", 1)[0]
    private = reference.sub(private_ref, signature)
    start = signature + " {\n"
    replace(start, re.sub(r"^G_L\d+ ", "static ", private) + ";\n"
            "static void node_rows_flush(void);\n"
            "static bool node_columns_coordinator(void) {\n"
            "    static int enabled = -1;\n"
            "    if (enabled < 0) {\n"
            '        const char *mode = getenv("GOOSE_EARLY_NODE_ROWS");\n'
            '        enabled = mode && (!strcmp(mode, "both") || !strcmp(mode, "coordinator"));\n'
            "    }\n"
            "    return enabled;\n"
            "}\n" + start +
            "    if (node_columns_coordinator()) {\n"
            "        g_column_fn145270(g_base, g_s9538, g_s9539, g_s9540);\n"
            "        if (node_rows.bytes && !node_rows.publishing) node_rows_flush();\n"
            "        return;\n"
            "    }\n")
elif not args.retain_at_return:
    replace('        prefix_part("launch_predecessor");',
            '        node_rows_flush();\n        prefix_part("launch_predecessor");')
print(f"Restored {len(changed)} original functions and built {len(cloned)} private checker functions")
args.output.write_text(source)
