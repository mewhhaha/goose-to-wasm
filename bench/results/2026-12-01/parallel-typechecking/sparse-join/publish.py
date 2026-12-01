#!/usr/bin/env python3
"""Publish node writes concurrently with disjoint checker tables."""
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


point = "static bool install_direct_rows(GRef p, GRef c, int64_t target) {"
replace(point, Path(__file__).with_name("publish.c").read_text() + "\n" + point)
replace("    size_t written = direct_segments_active ? direct_publish_segments(p, c) : 0;",
        """    DirectSegmentWriter writer = {0};
    pthread_t segment_thread;
    bool segment_started = false;
    size_t written = 0;
    if (direct_segments_active && direct_patchwise_active() && direct_parallel_stage(p)) {
        direct_prepare_segment_writer(p, c, &writer);
        segment_started = pthread_create(&segment_thread, NULL, direct_segment_writer, &writer) == 0;
        if (!segment_started) direct_segment_writer(&writer);
    } else if (direct_segments_active) written = direct_publish_segments(p, c);""")
point = "    const int reset[] = {T_P_type_properties, T_P_type_scan_marks, T_P_enum_fixed_cache};"
replace(point, """    if (segment_started) {
        SPARSE_REQUIRE(pthread_join(segment_thread, NULL) == 0);
        fputs("LIVE_DIRECT_PARALLEL_PUBLISH\\n", stderr);
    }
    written += writer.written;
""" + point)
args.output.write_text(source)
