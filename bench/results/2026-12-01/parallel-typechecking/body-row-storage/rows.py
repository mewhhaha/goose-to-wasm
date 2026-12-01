import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description="Give each fork a packed set of private checked node rows.")
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--first-layout", action="store_true", help="reproduce the initial two layouts")
args = parser.parse_args()
here = Path(__file__).parent
source = args.source.read_text()


def replace(old, new):
    global source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"{count} occurrences of {old!r}")
    source = source.replace(old, new, 1)


def insert(anchor, fragment):
    replace(anchor, (here / fragment).read_text() + "\n" + anchor)


insert("static GS_INLINE g_t4 g_load_4(GRef p)", "row-access.c")
for width in (4, 5, 17):
    for operation in ("load", "store"):
        for suffix, old in (("", "g_address"), ("_nn", "g_ptr")):
            name = f"g_{operation}{suffix}_{width}"
            hook = "node_overlay_read" if operation == "load" else "node_write_ptr"
            if old == "g_address":
                # Preserve the checked load/store's null-reference behavior.
                address = f"{hook}(g_ref(g_address(p)))"
            else:
                address = f"{hook}(p)"
            pattern = rf"(static GS_INLINE [^\n]*?\b{name}\(GRef p[^\n]*?)\b{old}\(p\)"
            source, count = re.subn(pattern, rf"\g<1>{address}", source)
            if count != 1:
                raise ValueError(f"{name}: {count} definitions")

for old in ("g_ptr", "g_address"):
    for qualifier, hook in (("const ", "node_overlay_read"), ("", "node_write_ptr")):
        cast = f"(({qualifier}g_t17*)"
        source = source.replace(cast + old + "(", cast + hook + "(")

replace(
    "    return r.data + (size_t)i * (size_t)width;",
    "    const uint8_t *row = r.data + (size_t)i * (size_t)width;\n"
    "    return width == 64 ? node_overlay_read(g_ref(row)) : row;",
)
replace(
    "    memcpy(&result, array.data + (size_t)target * sizeof result, sizeof result);",
    "    const uint8_t *row = array.data + (size_t)target * sizeof result;\n"
    "    memcpy(&result, node_overlay_read(g_ref(row)), sizeof result);",
)
insert("static void native_track(void) {", "row-runtime.c")
if args.first_layout:
    replace(
        '    return mode && (!strcmp(mode, "both") || !strcmp(mode, worker ? "workers" : "coordinator"));',
        '    return mode && (!strcmp(mode, "both") || (!worker && !strcmp(mode, "coordinator")));',
    )
replace(
    "    end_launch_mirror_tracking();\n}",
    "    end_launch_mirror_tracking();\n"
    "    if (node_rows_requested(true)) {\n"
    "        SPARSE_REQUIRE(!sparse_before[T_P_nodes].mirror && !worker_access_probe);\n"
    "        node_rows_start(&sparse_before[T_P_nodes], 'W');\n"
    "    }\n}",
)
replace(
    "    if (freeze_appends && frozen_append_fault(page)) return;",
    "    if (page - node_rows.base < node_rows.bytes) {\n"
    '        static const char message[] = "LIVE_BODY_ROWS_UNTRACKED_WRITE\\n";\n'
    "        (void)write(STDERR_FILENO, message, sizeof message - 1);\n"
    "        _exit(86);\n"
    "    }\n"
    "    if (freeze_appends && frozen_append_fault(page)) return;",
)
insert("static void pack_worker_table_inner(", "row-pack.c")
replace(
    "    if (!pack_complete_node_ranges(i, before, array, policy, diff, page_flags,",
    "    if (!pack_private_node_rows(i, before, array, policy, diff) &&\n"
    "        !pack_complete_node_ranges(i, before, array, policy, diff, page_flags,",
)
replace(
    "        native_owner_stage(PREDECESSOR);\n        native_detach();",
    "        native_owner_stage(PREDECESSOR);\n        native_detach();\n"
    "        if (node_rows_requested(false)) {\n"
    "            SPARSE_REQUIRE(!prelude_only && dual_snapshot && !dual_access_probe);\n"
    "            node_rows_start(&sparse_before[T_P_nodes], 'P');\n"
    "        }",
)
replace(
    '        prefix_part(stream_stage == 0 ? "to_open" : "between");',
    "        node_rows_flush();\n"
    '        prefix_part(stream_stage == 0 ? "to_open" : "between");',
)
args.output.write_text(source)
