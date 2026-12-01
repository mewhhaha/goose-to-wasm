#!/usr/bin/env python3
"""Resolve the keyed receipt's local roots in one pass through symbols."""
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


point = "static g_t1 read_emitter(int64_t base, GRef p, GRef c, int64_t function, int64_t route) {"
replace(point, Path(__file__).with_name("index.c").read_text() + "\n" + point)
point = """    int64_t at = PEER_EMITTER_HEADER + param_count;
    for (int64_t i = 0; i < count; ++i) {"""
replace(point, """    int64_t at = PEER_EMITTER_HEADER + param_count;
    const bool indexed = keyed && !direct_return_roots(function) && getenv("GOOSE_NATIVE_KEYED_INDEX");
    int64_t indexed_roots[PEER_MAX / PEER_EFFECT_HEADER];
    if (indexed) {
        const uint64_t before_index = delta_ns();
        if (!index_emitter_locals(&view, tokens, sources, packet, at, used, count, indexed_roots)) {
            gt_peer_reject(route, 48, at, used);
            return 0;
        }
        fprintf(stderr, "LIVE_KEYED_INDEX %" PRIu64 "\\n", delta_ns() - before_index);
    }
    for (int64_t i = 0; i < count; ++i) {""")
point = """            root = resolve_emitter_local(&view, tokens, sources, row, packet + at);
            if (root < 0 && direct_build_mode"""
replace(point, """            root = indexed ? indexed_roots[i] :
                resolve_emitter_local(&view, tokens, sources, row, packet + at);
            if (root < 0 && direct_build_mode""")
replace(
    """        const g_t1 applied = read_emitter(base, p, c, function, KEYED_ROUTE);
        keyed_codec_function = -1;""",
    """        const uint64_t start = delta_ns();
        const g_t1 applied = read_emitter(base, p, c, function, KEYED_ROUTE);
        fprintf(stderr, "LIVE_KEYED_READ %d %" PRIu64 "\\n", applied, delta_ns() - start);
        keyed_codec_function = -1;""",
)
point = "    const int64_t root_count = packet[8];"
replace(point, """    if (keyed) {
        uint64_t identity = UINT64_C(14695981039346656037);
        for (int64_t i = 0; i < count; ++i) {
            identity = (identity ^ (uint64_t)roots[i]) * UINT64_C(1099511628211);
            identity = (identity ^ (uint64_t)kinds[i]) * UINT64_C(1099511628211);
        }
        fprintf(stderr, "LIVE_KEYED_EFFECT_ROWS %" PRId64 " %016" PRIx64 "\\n", count, identity);
    }
""" + point)
args.output.write_text(source)
