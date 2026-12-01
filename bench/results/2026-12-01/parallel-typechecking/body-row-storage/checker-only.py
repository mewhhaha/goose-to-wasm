"""Leave node access hooks in the generated ordered checker call graph."""
import argparse
from collections import deque
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

definition = re.compile(r"^G_L\d+\s+[^\n]+\s+g_fn(\d+)\([^\n]*\) \{$", re.M)
reference = re.compile(r"\bg_fn(\d+)\b")
callback = re.search(r"=lease_begin_native\([^\n]*,g_fn(\d+)\);", source)[1]
runtime = source.index("    LeaseCheck check;")
functions = {}
calls = {}
for match in definition.finditer(source, 0, runtime):
    start = match.end()
    end = source.index("\n#endif", start)
    functions[match[1]] = start, end
    calls[match[1]] = set(reference.findall(source[start:end]))

# The handwritten protocol also reads and checks nodes through direct calls.
pending = deque([callback, *reference.findall(source[runtime:])])
reachable = set(pending)
while pending:
    number = pending.popleft()
    for callee in calls.get(number, ()):
        if callee not in reachable:
            reachable.add(callee)
            pending.append(callee)

whole_row = re.compile(r"\b(g_(?:load|store)(?:_nn)?_17)\(")
typed_scalar = re.compile(r"\bnode_(g_(?:load|store)(?:_nn)?_[45])\(")
field = re.compile(r"((?:const )?g_t17\*\))node_(?:overlay_read|write_ptr)\(")
rows = []
cursor = 0
counts = dict(checks=0, checker_row_calls=0, ordinary_row_calls=0, removed_scalar_calls=0,
              removed_field_calls=0)
for number, (start, end) in functions.items():
    rows.append(whole_row.sub(r"node_\1(", source[cursor:start]) if cursor else source[:start])
    body = source[start:end]
    if number in reachable:
        counts["checks"] += 1
        body, added = whole_row.subn(r"node_\1(", body)
        counts["checker_row_calls"] += added
    else:
        counts["ordinary_row_calls"] += len(whole_row.findall(body))
        body, removed = typed_scalar.subn(r"\1(", body)
        counts["removed_scalar_calls"] += removed
        body, removed = field.subn(r"\1g_ptr(", body)
        counts["removed_field_calls"] += removed
    rows.append(body)
    cursor = end
rows.append(source[cursor:])
source = "".join(rows)
for operation, hook in (("load", "node_overlay_read"), ("store", "node_write_ptr")):
    for suffix in ("", "_nn"):
        name = f"g_{operation}{suffix}_17"
        pattern = rf"^static GS_INLINE [^\n]+\b{name}\([^\n]+\}}$"
        match = re.search(pattern, source, re.M)
        assert match is not None, name
        specialized = match[0].replace(name + "(", "node_" + name + "(", 1)
        checked = "g_ref(g_address(p))" if not suffix else "p"
        raw = "g_address(p)" if not suffix else "g_ptr(p)"
        original = match[0].replace(f"{hook}({checked})", raw)
        assert original != match[0], name
        source = source[:match.start()] + original + "\n" + specialized + source[match.end():]

print(counts)
args.output.write_text(source)
