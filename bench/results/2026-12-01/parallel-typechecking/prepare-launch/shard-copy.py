#!/usr/bin/env python3
"""Stage disjoint 2 MiB shards of existing launch windows in parallel."""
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


old = """        size_t pages = h->bytes / native_page;
        for (size_t first = 0; first < pages;) {
            if (!h->keep[first]) { ++first; continue; }
            size_t end = first + 1;
            while (end < pages && h->keep[end]) ++end;
            memcpy(h->image + first * native_page,
                   (const uint8_t *)h->address + first * native_page,
                   (end - first) * native_page);
            first = end;
        }
        // The fork snapshot supplies the original bytes until this window"""
replacement = """        copy_hybrid_range(h, 0, h->bytes / native_page);
        // The fork snapshot supplies the original bytes until this window"""
replace(old, replacement)
needle = """static size_t hybrid_next;"""
replace(needle, """static void copy_hybrid_range(const InheritedHole *h, size_t first, size_t pages) {
    while (first < pages) {
        if (!h->keep[first]) { ++first; continue; }
        size_t end = first + 1;
        while (end < pages && h->keep[end]) ++end;
        memcpy(h->image + first * native_page,
               (const uint8_t *)h->address + first * native_page,
               (end - first) * native_page);
        first = end;
    }
}

""" + needle)
needle = """static void copy_hybrid_windows(int64_t jobs) {
    hybrid_next = 0;"""
replace(needle, Path(__file__).with_name("shard-copy.c").read_text() + "\n" + needle + """
    const bool shard = !hybrid_worker && jobs > 1 &&
                       getenv("GOOSE_NATIVE_SHARD_MIRROR_COPY") && build_hybrid_shards();
    void *(*copy)(void *) = shard ? copy_hybrid_shards : copy_hybrid_spans;
    size_t parts = shard ? hybrid_shard_count : inherited_hole_count;
    uint64_t start = delta_ns();""")
needle = """           started + 1 < inherited_hole_count &&
           pthread_create(&workers[started], NULL, copy_hybrid_spans, NULL) == 0)
        ++started;
    copy_hybrid_spans(NULL);
    for (size_t i = 0; i < started; ++i) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
}"""
replace(needle, """           started + 1 < parts &&
           pthread_create(&workers[started], NULL, copy, NULL) == 0)
        ++started;
    copy(NULL);
    for (size_t i = 0; i < started; ++i) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
    fprintf(stderr, "LIVE_MIRROR_COPY %d %zu %zu %" PRIu64 "\\n",
            shard, parts, started + 1, delta_ns() - start);
}""")
args.output.write_text(source)
