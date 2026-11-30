#!/usr/bin/env python3
"""Attribute repeated checks to their original Blot2 source declarations."""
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


replace(
    "static void report_build_tables(GRef p, GRef c) {",
    """static void report_build_frames(GRef p, GRef c, int64_t first, char role) {
    if (!getenv("GOOSE_NATIVE_BUILD_FRAMES")) return;
    OwnerRows frames = owner_table(p, c, T_C_need_frames);
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    OwnerRows tokens = owner_table(p, c, T_P_tokens);
    OwnerRows sources = owner_table(p, c, T_P_sources);
    OwnerRows text = owner_table(p, c, T_P_text);
    for (int64_t i = first; i < frames.len; ++i) {
        const uint8_t *frame = owner_row(frames, i, 16);
        int64_t function = cell64(frame, 0), parent = cell64(frame, 8);
        if (function < 0 || function >= nodes.len) continue;
        const uint8_t *node = owner_row(nodes, function, 64);
        int32_t tok = cell32(node, 20), kind = cell32(node, 16);
        if (tok < 0 || tok >= tokens.len) continue;
        const uint8_t *token = owner_row(tokens, tok, 32);
        uint16_t source;
        memcpy(&source, token + 28, sizeof source);
        if (source >= sources.len) continue;
        const uint8_t *file = owner_row(sources, source, 65);
        int64_t path = cell64(file, 0), length = cell64(file, 8);
        int64_t position = (int64_t)cell32(token, 8) - cell64(file, 16);
        if (path < 0 || length < 0 || length > 1024 || length > text.len - path) continue;
        if (position < 0 || position >= cell64(file, 24)) position = -1;
        fprintf(stderr, "LIVE_BUILD_FRAME %c %" PRId64 " %" PRId64 " %" PRId64
                " %" PRId32 " %" PRId64 " %" PRId32 " %.*s\\n", role, i, parent,
                function, kind, position, cell32(token, 24), (int)length,
                (const char *)text.data + path);
    }
}

static void report_build_tables(GRef p, GRef c) {""",
)
replace(
    """    if (added_diagnostics) {
        OwnerRows errors""",
    """    report_build_frames(p, c, frames, 'W');
    if (added_diagnostics) {
        OwnerRows errors""",
)
replace(
    """        report_build_tables(p, c);
        reap_build_complete_owner();""",
    """        report_build_frames(p, c, frames, 'P');
        report_build_tables(p, c);
        reap_build_complete_owner();""",
)
args.output.write_text(source)
