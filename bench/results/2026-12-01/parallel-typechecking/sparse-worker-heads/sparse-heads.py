#!/usr/bin/env python3
"""Skip default rows in the two worker-local checker head tables."""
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


base = Path(__file__).parent
needle = "static GS_NOINLINE __attribute__((cold)) GRef g_push_slot_slow("
replace(needle, (base / "worker-heads.c").read_text() + "\n" + needle)

# No other field of this generated Checker uses the head-array type.
refs = re.compile(r"g_t1462 (g_v\d+)=\(\(const g_t180\*\)g_ptr\(g_v\d+\)\)->f(18|45);")
functions = re.split(r"(?m)(?=^G_L\d+ \w+ g_fn\d+\()", source)
accesses, grows = 0, 0
for i, function in enumerate(functions):
    for ref, field in refs.findall(function):
        only_ref = re.compile(rf"\b{ref}\b")
        uses = [line for line in function.splitlines() if only_ref.search(line)]
        for line in uses:
            call = re.search(
                rf"(?P<name>g_element_(?:at|unchecked)_nn)\({ref},3,-1,0,20,[^\n;]+\)", line
            )
            if call:
                result, = re.findall(r"^GRef (g_v\d+)=", line)
                write = f"((g_t162*)g_ptr({result}))->" in function
                assert write != (f"((const g_t162*)g_ptr({result}))->" in function), line
                name = call["name"].removeprefix("g_element_").removesuffix("_nn")
                flag = "true" if write else "false"
                new_line = line[:call.start()] + f"worker_head_{name}" + call[0][len(call["name"]):-1]
                new_line += f",{flag})" + line[call.end():]
                assert function.count(line) == 1
                function = function.replace(line, new_line)
                accesses += 1
            elif f"g_reserve({ref}," in line:
                count = re.fullmatch(rf"g_reserve\({ref},3,-1,0,20,(g_v\d+)\);", line)[1]
                start = function.index(line)
                end = function.index(f"g_set_len({ref},3,-1,0,{count});",
                                     function.index("g_clone_162", start))
                end = function.index("\n", end)
                new = f"if(!extend_worker_heads({ref},{count})){{\n{function[start:end]}\n}}"
                function = function[:start] + new + function[end:]
                grows += 1
            elif f"g_push_slot_nn({ref}," in line:
                # The return-root store grows to the owner once, before entering
                # its ordinary per-slot default fill loop.
                loop = re.search(
                    r"(?m)^(\{)\nfor\(;;\) \{\n"
                    r"(g_t1515 g_v12=g_s8881;\ng_t1462 g_v13=.*?->f45;)\n",
                    function,
                )
                assert field == "45" and loop
                replacement = (
                    "{\n" + loop[2] + "\n"
                    "if(!extend_worker_heads(g_v13,g_s8882.f0+INT64_C(1)))\nfor(;;) {\n"
                )
                function = function[:loop.start()] + replacement + function[loop.end():]
                grows += 1
            else:
                assert any(marker in line for marker in (
                    f"g_t1462 {ref}=", f"g_len_nn({ref},", f"g_set_len({ref},",
                    f"g_element_unchecked({ref},"
                )), line
    functions[i] = function
assert (accesses, grows) == (23, 2), (accesses, grows)
source = "".join(functions)

needle = "static void pack_index_tail(size_t table,"
replace(needle, (base / "publish-heads.c").read_text() + "\n\n" + needle)
replace(
    "    const int64_t count = end - first;\n    uint8_t empty[SPARSE_WIDTH];",
    "    if (pack_worker_heads(table, rows, first, end, diff)) return;\n"
    "    const int64_t count = end - first;\n    uint8_t empty[SPARSE_WIDTH];",
)
for indent, follow in (("    ", "if (sparse) protect_worker_holes();"),
                       ("                ", "if (dual_snapshot) protect_worker_holes();")):
    replace(
        f"{indent}native_track();\n{indent}{follow}",
        f"{indent}native_track();\n{indent}bind_worker_heads(p, c);\n{indent}{follow}",
    )
args.output.write_text(source)
