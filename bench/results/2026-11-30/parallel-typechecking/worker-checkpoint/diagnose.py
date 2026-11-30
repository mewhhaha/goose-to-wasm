#!/usr/bin/env python3
"""Point the length audit at the first divergent node allocation."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


mark = 'static void live_verify_nodes(GRef p, GRef c) {'
replace(mark, Path(__file__).with_name('diagnose.c').read_text() + '\n' + mark)
mark = '    SPARSE_REQUIRE(serial.len == live_projected_len && serial.width == sizeof *live_projected);'
replace(mark, '''    if (serial.len != live_projected_len) checkpoint_node_lengths(serial);
''' + mark)
# The ownership maps and event tape stay live through the ordered reference.
# Appends were already closed, so use only the current projection and trace.
args.output.write_text(s)
