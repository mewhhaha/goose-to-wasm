#!/usr/bin/env python3
"""Back the hot compiler regions before the launch and share frozen bytes."""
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


base = Path(__file__).parent
needle = "static void g_runtime_start(int argc,char **argv,int64_t regions,int64_t worker_regions) {"
replace(needle, (base / "arena.c").read_text() + "\n" + needle)
replace("    g_region_pool_begin(regions);\n    if(!g_atexit_registered)",
        "    g_region_pool_begin(regions);\n    arena_begin();\n    if(!g_atexit_registered)")
replace("    gs_stack_init(&region->stack);region->base=region->stack.top;region->usable=G_REGION_USABLE();\n}",
        "    gs_stack_init(&region->stack);region->base=region->stack.top;region->usable=G_REGION_USABLE();\n"
        "    arena_map_region(region);\n}")
needle = "static bool stage_hybrid_windows(int64_t jobs, uint64_t start) {"
replace(needle, (base / "publish.c").read_text() + "\n" + needle)
replace("    if (mirror && !open_launch_mirror()) return false;",
        """    if (mirror && arena_borrow_launch()) {
        fprintf(stderr, "LIVE_INHERIT_HOLES %zu %zu %" PRIu64 "\\n",
                inherited_hole_count, pages, delta_ns() - start);
        fputs("LIVE_HYBRID_COPIED 0\\n", stderr);
        return true;
    }
    if (mirror && !open_launch_mirror()) return false;""")
replace('        const char *dual_plan = getenv("GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN");',
        '        arena_make_private();\n        const char *dual_plan = getenv("GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN");')
args.output.write_text(source)
