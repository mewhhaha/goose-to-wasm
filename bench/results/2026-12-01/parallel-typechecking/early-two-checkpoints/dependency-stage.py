#!/usr/bin/env python3
"""Allow the dependency-list diagnostic at the first two-checkpoint audit."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = '''    const char *path = getenv("GOOSE_NATIVE_CHECKPOINT_DUMP");
    if (!path || stream_stage != 1) return;'''
replacement = '''    const char *path = getenv("GOOSE_NATIVE_CHECKPOINT_DUMP");
    if (!path || (stream_stage != 1 && !trace_early_origin())) return;'''
assert source.count(anchor) == 1
args.output.write_text(source.replace(anchor, replacement))
