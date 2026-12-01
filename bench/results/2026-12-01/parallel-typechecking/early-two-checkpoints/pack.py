#!/usr/bin/env python3
"""Encode each streamed Blot2 checkpoint with existing independent table lanes."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = '    const bool complete = three_checkpoints && stream_stage == 1 && stream_target == 1037136;'
replacement = '''    const char *stream_lanes = getenv("GOOSE_NATIVE_PACK_STREAM");
    const bool streamed_pair = stream_lanes && !three_checkpoints && !independent_complete &&
                               !prelude_only && compact_nodes && stream_target == 1037136;
    const bool first_lanes = streamed_pair && stream_stage == 0 && checkpoint_stop == 1028193 &&
                             strcmp(stream_lanes, "second");
    const bool second_lanes = streamed_pair && stream_stage == 1 && strcmp(stream_lanes, "first");
    const bool complete = (three_checkpoints && stream_stage == 1 && stream_target == 1037136) ||
                          first_lanes || second_lanes;'''
assert source.count(anchor) == 1
args.output.write_text(source.replace(anchor, replacement))
