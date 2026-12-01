#!/usr/bin/env python3
"""Replay one missing specialization through the normal checker in the isolated worker."""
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
replace(point, Path(__file__).with_name("replay.c").read_text() + "\n" + point)
replace(
    """        else if (row[0] == PEER_LOCAL && row[7])
            root = resolve_emitter_local(&view, tokens, sources, row, packet + at);""",
    """        else if (row[0] == PEER_LOCAL && row[7]) {
            root = resolve_emitter_local(&view, tokens, sources, row, packet + at);
            if (root < 0 && direct_build_mode && build_peer_consumer &&
                direct_return_roots(function) && getenv("GOOSE_NATIVE_REPLAY_PEER_OWNER")) {
                bool replayed = replay_local_owner(base, p, c, function, &view, row, packet + at);
                view = emitter_owner_view(p, c);
                lists = owner_table(p, c, T_C_effect_lists);
                tokens = owner_table(p, c, T_P_tokens);
                sources = owner_table(p, c, T_P_sources);
                if (replayed) root = resolve_emitter_local(&view, tokens, sources, row, packet + at);
            }
        }""",
)
args.output.write_text(source)
