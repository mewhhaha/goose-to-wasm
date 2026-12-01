#!/usr/bin/env python3
"""Measure the post-check comparison separately from preparation."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

point = """        if (build_share && !inspect_build_packet(p, c, ordered_demand))
            fputs("LIVE_BUILD_SHARED_REJECT\\n", stderr);"""
assert source.count(point) == 1
source = source.replace(point, """        if (build_share) {
            const bool audit = getenv("GOOSE_NATIVE_ALLOC_TIMING_NO_AUDIT") == NULL;
            const uint64_t began = delta_ns();
            if (audit && !inspect_build_packet(p, c, ordered_demand))
                fputs("LIVE_BUILD_SHARED_REJECT\\n", stderr);
            fprintf(stderr, "LIVE_BUILD_POST_CHECK %d %" PRIu64 "\\n", audit, delta_ns() - began);
        }""")
args.output.write_text(source)
