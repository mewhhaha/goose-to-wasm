#!/usr/bin/env python3
"""Route validated summaries from the first checkpoint worker to the second."""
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


needle = "static PeerExchange *peer_exchange;"
replace(needle, needle + """
static bool sibling_peer, sibling_peer_consumer;""")
needle = "    peer->mode = mode;"
replace(needle, needle + """
    sibling_peer = getenv("GOOSE_NATIVE_SIBLING_REUSE") != NULL;
    if (sibling_peer && (mode != PEER_READY || getenv("GOOSE_LEASE_AUDIT"))) abort();""")
needle = "    if (target == peer->future) return delta_child ? 3 : 4;"
replace(needle, """    if (sibling_peer && (!delta_child || target < 0 || target >= peer->node_limit)) return 0;
    if (!sibling_peer && target == peer->future) return delta_child ? 3 : 4;""")
needle = "    PeerSlot *slot = &peer->slots[left];\n    if (delta_child) {"
replace(needle, """    PeerSlot *slot = &peer->slots[left];
    if (sibling_peer ? sibling_peer_consumer : delta_child) {""")
needle = "    if (delta_child || slot->published) abort();"
replace(needle, """    if ((sibling_peer ? (!delta_child || sibling_peer_consumer) : delta_child) ||
        slot->published) abort();""")
needle = """static void peer_producer_complete(void) {
    if (!peer_exchange) return;"""
replace(needle, """static void peer_producer_complete(void) {
    if (!peer_exchange || sibling_peer) return;""")
needle = """    stream_next(WORKER);
    checkpoint_root = -1;"""
replace(needle, """    stream_next(WORKER);
    sibling_peer_consumer = sibling_peer;
    checkpoint_root = -1;""")
needle = """                   (!peer_exchange || (prelude_only && ordered_prelude_mode && !early_frontend &&
                                       !root_input && peer_at_demand && !peer_exchange->audit)) &&"""
replace(needle, """                   (!peer_exchange ||
                    (sibling_peer && independent_complete && !prelude_only && !early_frontend &&
                     !ordered_prelude_mode && root_input) ||
                    (prelude_only && ordered_prelude_mode && !early_frontend &&
                     !root_input && peer_at_demand && !peer_exchange->audit)) &&""")
needle = """    native_owner_close();
    peer_complete();
    owned_side = -1;"""
replace(needle, """    native_owner_close();
    if (sibling_peer) {
        // The other child still owns its shared mapping during fallback.
        munmap(peer_exchange, sizeof *peer_exchange);
        peer_exchange = NULL;
    } else peer_complete();
    owned_side = -1;""")
args.output.write_text(source)
