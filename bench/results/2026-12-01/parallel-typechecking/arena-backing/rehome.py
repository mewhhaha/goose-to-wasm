#!/usr/bin/env python3
"""Move durable checked tables back to anonymous pages after the last join."""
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


needle = "static void finish_worker_isolation(bool parent) {"
replace(needle, Path(__file__).with_name("rehome.c").read_text() + "\n" + needle)
replace("""        stream_forget_map();
        peer_complete();
        look_print("PREDECESSOR", &look_state.predecessor);""",
        """        if (independent_complete && !prelude_only && stream_stage == 1 && install_mode == 2)
            rehome_arena_windows(p, c);
        stream_forget_map();
        peer_complete();
        look_print("PREDECESSOR", &look_state.predecessor);""")
args.output.write_text(source)
