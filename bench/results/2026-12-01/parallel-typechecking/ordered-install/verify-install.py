#!/usr/bin/env python3
"""Check that the packet covers every changed node and both resource counters."""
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


replace("static size_t staged_patch_count;",
        "static size_t staged_patch_count;\nstatic bool direct_nodes_complete;")
point = '    fprintf(stderr, "LIVE_BUILD_NODE_MERGE_STAGE %zu %zu %zu %zu\\n",'
replace(point, "    direct_nodes_complete = !missing && staged_patch_count == total;\n" + point)
replace("    bool complete = staged_patches != NULL;",
        "    bool complete = staged_patches && direct_nodes_complete;")
point = '        if (!installed) look_check(base, p, c, target, check, &work);'
replace(point, """        int64_t projected_expansion = -1;
        if (direct_inventory_active && direct_rows_complete)
            direct_expansion_count(p, c, &projected_expansion);
""" + point)
point = "        if (direct_inventory_active) direct_inventory_report(p, c);"
replace(point, """        if (direct_inventory_active && projected_expansion >= 0) {
            const DeltaChecker *ordered = (const DeltaChecker *)g_address(c);
            fprintf(stderr, "LIVE_DIRECT_COUNTER_COMPARE %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 "\\n",
                    projected_expansion, ordered->C_expansion_nodes,
                    planned_ids[O_FLOW].final - 1, ordered->C_flow_clock);
        }
""" + point)
args.output.write_text(source)
