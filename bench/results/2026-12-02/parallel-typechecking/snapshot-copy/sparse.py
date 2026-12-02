#!/usr/bin/env python3
"""Use earlier first-launch offsets as an advisory prefault plan."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def insert(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


helper = "static void *first_image_prepare(void *unused) {"
insert(helper, r'''static bool first_image_touch(uint8_t *view, size_t page) {
    const char *path = getenv("GOOSE_FIRST_SNAPSHOT_IMAGE_HINT");
    if (!path) {
        (void)madvise(view, first_image.bytes, MADV_HUGEPAGE);
        for (size_t offset = 0; offset < first_image.bytes; offset += page)
            ((volatile uint8_t *)view)[offset] = 0;
        return true;
    }

    FILE *hint = fopen(path, "r");
    if (!hint) return false;
    size_t cursor = 0, ranges = 0, pages = 0, low, high;
    int fields;
    while ((fields = fscanf(hint, "%zu %zu", &low, &high)) == 2) {
        if (low >= high || low < cursor || high > first_image.bytes || low % page || high % page) break;
        for (size_t offset = low; offset < high; offset += page)
            ((volatile uint8_t *)view)[offset] = 0;
        cursor = high;
        pages += (high - low) / page;
        ++ranges;
    }
    bool ok = fields == EOF && !ferror(hint) && ranges;
    SPARSE_REQUIRE(fclose(hint) == 0);
    fprintf(stderr, "LIVE_FIRST_IMAGE_HINT %d %zu %zu\n", ok, ranges, pages);
    return ok;
}

''' + helper)
old = """            if (madvise(view, first_image.bytes, MADV_DONTFORK) == 0) {
                (void)madvise(view, first_image.bytes, MADV_HUGEPAGE);
                for (size_t offset = 0; offset < first_image.bytes; offset += (size_t)page)
                    ((volatile uint8_t *)view)[offset] = 0;
                first_image.fd = fd;"""
new = """            if (madvise(view, first_image.bytes, MADV_DONTFORK) == 0 &&
                first_image_touch(view, (size_t)page)) {
                first_image.fd = fd;"""
insert(old, new)
old = "    uint8_t *prepared = first_image_take(bytes, &first_launch_mirror_fd);"
insert(old, r'''    if (getenv("GOOSE_FIRST_SNAPSHOT_IMAGE_CAPTURE")) {
        for (size_t index = 0; index < first_inherited_hole_count; ++index) {
            const first_InheritedHole *h = &first_inherited_holes[index];
            if (!h->populated || h->installed) continue;
            size_t pages = h->bytes / first_native_page;
            for (size_t first = 0; first < pages;) {
                if (!h->keep[first]) { ++first; continue; }
                size_t end = first + 1;
                while (end < pages && h->keep[end]) ++end;
                fprintf(stderr, "LIVE_FIRST_PLAN_RANGE %zu %zu\n",
                        h->mirror_offset + first * first_native_page,
                        h->mirror_offset + end * first_native_page);
                first = end;
            }
        }
    }
''' + old)
args.output.write_text(source)
