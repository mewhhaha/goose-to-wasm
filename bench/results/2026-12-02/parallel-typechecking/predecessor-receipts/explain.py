#!/usr/bin/env python3
"""Forward the second predecessor body that requests uniqueness checking."""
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
    """static bool predecessor_receipt_selected(int64_t token) {
    return token == 941758 && getenv("GOOSE_DISPATCH_PREDECESSOR_RECEIPT") != NULL;
}""",
    """static int64_t predecessor_receipt_target(int64_t token) {
    if (token == 941758 && getenv("GOOSE_DISPATCH_PREDECESSOR_RECEIPT")) return 546931;
    if (token == 947325 && getenv("GOOSE_DISPATCH_EXPLAIN_RECEIPT")) return 549778;
    return -1;
}

static bool predecessor_receipt_selected(int64_t token) {
    return predecessor_receipt_target(token) >= 0;
}""",
)
replace(
    """    const bool predecessor = sibling_peer && predecessor_receipt_selected(token);
    if (predecessor) {
        if (target != 546931 || target >= peer->node_limit ||""",
    """    const int64_t predecessor = sibling_peer ? predecessor_receipt_target(token) : -1;
    if (predecessor >= 0) {
        if (target != predecessor || target >= peer->node_limit ||""",
)
replace(
    """    const bool ordered_producer = sibling_peer && route <= PEER_SLOTS &&
        predecessor_receipt_selected(peer_exchange->tokens[route - 1]);
    if ((ordered_producer ? delta_child || slot->producer != 546931 :""",
    """    const int64_t ordered_producer = sibling_peer && route <= PEER_SLOTS ?
        predecessor_receipt_target(peer_exchange->tokens[route - 1]) : -1;
    if ((ordered_producer >= 0 ? delta_child || slot->producer != ordered_producer :""",
)
args.output.write_text(source)
