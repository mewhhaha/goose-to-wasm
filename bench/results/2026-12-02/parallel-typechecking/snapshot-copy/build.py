#!/usr/bin/env python3
"""Use optional streaming stores for the existing checker snapshots."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--first-image", action="store_true")
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


anchor = "static void copy_hybrid_range(const InheritedHole *h, size_t first, size_t pages) {"
replace(anchor, Path(__file__).with_name("copy.c").read_text() + "\n" + anchor)
for prefix in ("", "first_"):
    extend = f"static void {prefix}copy_hybrid_windows(int64_t jobs) {{\n    {prefix}hybrid_next = 0;"
    side = "first" if prefix else "later"
    replace(extend, extend + f'\n    snapshot_{side}_mode = snapshot_copy_option("{side}", &jobs);')
    page = f"{prefix}native_page"
    transfer = (f"        memcpy(h->image + first * {page},\n"
                f"               (const uint8_t *)h->address + first * {page},\n"
                f"               (end - first) * {page});")
    replace(transfer, (f"        snapshot_copy(snapshot_{side}_mode, h->image + first * {page},\n"
                       f"                      (const uint8_t *)h->address + first * {page},\n"
                       f"                      (end - first) * {page});"))
    end = f"    for (size_t i = 0; i < started; ++i) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);\n"
    end += '    fprintf(stderr, "LIVE_MIRROR_COPY %d %zu %zu %" PRIu64 "\\n",\n'
    end += f"            shard, parts, started + 1, {prefix}delta_ns() - start);"
    replace(end, end + f'''\n    fprintf(stderr, "LIVE_SNAPSHOT_COPY {side} %d %zu\\n",
            snapshot_{side}_mode, started + 1);''')

if args.first_image:
    anchor = "void pair_image_start(void) {"
    replace(anchor, Path(__file__).with_name("first-image.c").read_text() + "\n" +
            anchor + "\n    first_image_start();")
    anchor = """static bool first_open_launch_mirror(void) {
    size_t bytes = first_launch_mirror_extent();
    if (!bytes) return false;"""
    replace(anchor, anchor + """
    uint8_t *prepared = first_image_take(bytes, &first_launch_mirror_fd);
    if (prepared) {
        for (size_t i = 0; i < first_inherited_hole_count; ++i) {
            first_InheritedHole *h = &first_inherited_holes[i];
            if (h->populated && !h->installed) h->image = prepared + h->mirror_offset;
        }
        return true;
    }""")
    anchor = """        if (h->populated) {
            int sharing = first_dual_snapshot ? MAP_PRIVATE : MAP_SHARED;"""
    replace(anchor, anchor.replace("h->populated)", "h->populated && !h->image)"))
args.output.write_text(source)
