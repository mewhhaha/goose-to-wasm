#!/usr/bin/env python3
"""Trace the stage-zero writes to the live initOpen root list."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()
needle = '''    if (!prepare_root_watching) return;
    if (value != -4827'''
replacement = r'''    if (!prepare_root_watching) return;
    if (value == -9286 && stream_stage == 0) {
        fprintf(stderr, "LIVE_INIT_ROOT_WRITE %" PRIu64 " %" PRId64 "\n", delta_ns(), head);
        return;
    }
    if (value != -4827'''
if source.count(needle) != 1:
    raise ValueError('expected one stage-zero root trace hook')
args.output.write_text(source.replace(needle, replacement))
