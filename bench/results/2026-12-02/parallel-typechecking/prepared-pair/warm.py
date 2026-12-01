#!/usr/bin/env python3
"""Warm both sealed packet views before their ordered adoption."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace("typedef struct {\n    uint64_t launch, protection_start, work_start, work_end, pack_end, demand;",
        "enum { PAIR_PACK_RUNS = 4 };\n"
        "typedef struct {\n    uint64_t launch, protection_start, work_start, work_end, pack_end, demand;")
replace("    size_t bytes, pack_gap, dirty_pages, changed_rows, faults;",
        "    size_t bytes, pack_gap, dirty_pages, changed_rows, faults;\n"
        "    size_t warm_count, warm_stride, warm_used[PAIR_PACK_RUNS];")
replace("        rest = lanes[PACK_LANES - 1].out;",
        """        _Static_assert(PACK_LANES <= PAIR_PACK_RUNS, "packet preparation capacity");
        native_shared->warm_count = PACK_LANES;
        native_shared->warm_stride = stride;
        rest = lanes[PACK_LANES - 1].out;""")
replace("            PacketWriter *out = &lanes[lane].out;",
        "            PacketWriter *out = &lanes[lane].out;\n"
        "            native_shared->warm_used[lane] = out->cursor - lane*stride;")
replace("        native_shared->pack_gap = boundary - nodes.out.cursor;",
        "        native_shared->pack_gap = boundary - nodes.out.cursor;\n"
        "        native_shared->warm_count = 2;\n"
        "        native_shared->warm_stride = boundary;\n"
        "        native_shared->warm_used[0] = nodes.out.cursor;")
replace("    native_shared->bytes = rest.cursor;",
        """    if (!native_shared->warm_count) native_shared->warm_count = 1;
    size_t final_range = native_shared->warm_count - 1;
    native_shared->warm_used[final_range] = rest.cursor - final_range*native_shared->warm_stride;
    native_shared->bytes = rest.cursor;""")
anchor = 'static bool native_ready(void) {'
implementation = Path(__file__).with_name('warm.c').read_text()
# These stream descriptors are defined later in the generated source. Their
# values are passed down by the coordinator after it launches both workers.
start = implementation.index('static void pair_packet_begin(void) {')
end = implementation.index('static bool pair_packet_accept', start)
begin = implementation[start:end]
implementation = implementation[:start] + implementation[end:]
replace(anchor, implementation + '\n' + anchor + '\n    pair_packet_join(&pair_packets[stream_stage == 1], false);')
replace('    } else shared_appends_accept();\n    return true;\n}',
        '    } else if (!pair_packet_accept()) shared_appends_accept();\n    return true;\n}')
anchor = 'static int64_t reject_checker_worker(bool packet_read) {'
replace(anchor, begin + anchor + '\n    pair_packet_discard();')
replace('        if (prelude_only) begin_packet_prepare();',
        '        if (prelude_only) begin_packet_prepare();\n        else pair_packet_begin();')
target.write_text(text)
