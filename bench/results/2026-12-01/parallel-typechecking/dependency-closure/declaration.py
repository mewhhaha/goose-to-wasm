#!/usr/bin/env python3
"""Check an unfinished stable declaration when a peer refers to its local."""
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
replace(point, Path(__file__).with_name("declaration.c").read_text() + "\n" + point)
replace(
    """                bool replayed = replay_local_owner(base, p, c, function, &view, row, packet + at);""",
    """                const bool replayed = packet[at] == STABLE_DECLARE
                    ? replay_local_declaration(base, p, c, function, &view, row, packet + at)
                    : replay_local_owner(base, p, c, function, &view, row, packet + at);""",
)
args.output.write_text(source)
