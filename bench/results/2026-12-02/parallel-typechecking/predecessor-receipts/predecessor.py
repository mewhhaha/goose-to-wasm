#!/usr/bin/env python3
"""Try a ready-only receipt from the ordered Blot2 predecessor."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


replace(
    """int64_t gt_peer_enter(int64_t token, int64_t target) {
    PeerExchange *peer = peer_exchange;
    if (!peer) return 0;
    if (sibling_peer && (!delta_child || sibling_peer_excluded || target < 0 || target >= peer->node_limit)) return 0;""",
    """static bool predecessor_receipt_selected(int64_t token) {
    return token == 941758 && getenv("GOOSE_DISPATCH_PREDECESSOR_RECEIPT") != NULL;
}

int64_t gt_peer_enter(int64_t token, int64_t target) {
    PeerExchange *peer = peer_exchange;
    if (!peer) return 0;
    const bool predecessor = sibling_peer && predecessor_receipt_selected(token);
    if (predecessor) {
        if (target != 546931 || target >= peer->node_limit ||
            (delta_child && (!sibling_peer_consumer || sibling_peer_excluded))) return 0;
    } else if (sibling_peer &&
               (!delta_child || sibling_peer_excluded || target < 0 || target >= peer->node_limit)) return 0;""",
)
replace(
    """    if ((sibling_peer ? (!delta_child || sibling_peer_consumer) : delta_child) ||
        slot->published) abort();""",
    """    const bool ordered_producer = sibling_peer && route <= PEER_SLOTS &&
        predecessor_receipt_selected(peer_exchange->tokens[route - 1]);
    if ((ordered_producer ? delta_child || slot->producer != 546931 :
            sibling_peer ? (!delta_child || sibling_peer_consumer) : delta_child) ||
        slot->published) abort();""",
)
replace(
    """static bool effect_receipt_selected(int64_t token) {
    if (!getenv("GOOSE_DISPATCH_EFFECT_RECEIPT")) return false;""",
    """static bool effect_receipt_selected(int64_t token) {
    if (predecessor_receipt_selected(token)) return true;
    if (!getenv("GOOSE_DISPATCH_EFFECT_RECEIPT")) return false;""",
)
replace(
    """    return token == 774401 && getenv("GOOSE_DISPATCH_RETURN_RECEIPT") != NULL;""",
    """    return predecessor_receipt_selected(token) ||
        (token == 774401 && getenv("GOOSE_DISPATCH_RETURN_RECEIPT") != NULL);""",
)
replace(
    """    const int64_t result = cell64(signature, 8);
    /* Inferred signatures take the ordinary checker path. */""",
    """    const int64_t result = cell64(signature, 8);
    /* For the inherited predecessor body the result must be in the common
       type prefix. The two processes can reuse the same numeric type ID. */
    if (predecessor_receipt_selected(packet[2]) &&
        (result < 0 || result >= peer_exchange->type_limit)) return 0;
    /* Inferred signatures take the ordinary checker path. */""",
)
args.output.write_text(source)
