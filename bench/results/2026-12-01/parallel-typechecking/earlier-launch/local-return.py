#!/usr/bin/env python3
"""Verify return roots referring to a local present in both sides of the cut."""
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


replace("PEER_RETURN_WORDS = 5", "PEER_RETURN_WORDS = 9")
replace(
    """                    wire[2] = cell64(sym, 32);
                } else {
                    fprintf(stderr, "LIVE_INHERITED_ROOT_REJECT""",
    """                    wire[2] = cell64(sym, 32);
                } else if (root < receipt_symbol_limit && owner >= 0 &&
                           owner < receipt_node_limit && cell64(sym, 0) >= 0) {
                    wire[1] = PEER_LOCAL;
                    wire[5] = owner;
                    wire[6] = cell64(sym, 32);
                    wire[7] = cell64(sym, 0);
                    wire[8] = flags;
                    fprintf(stderr, "LIVE_INHERITED_RETURN_LOCAL %" PRId64 " %" PRId64
                            " %" PRId64 " %" PRId64 "\\n", function, root, owner, wire[7]);
                } else {
                    fprintf(stderr, "LIVE_INHERITED_ROOT_REJECT""",
)
replace(
    """        else if (row[1] == PEER_FORMAL && row[2] >= 0 && row[2] < param_count)
            root = parameters[row[2]];
        if (root < -2""",
    """        else if (row[1] == PEER_FORMAL && row[2] >= 0 && row[2] < param_count)
            root = parameters[row[2]];
        else if (row[1] == PEER_LOCAL && row[2] >= 0 && row[2] < receipt_symbol_limit &&
                 row[5] >= 0 && row[5] < receipt_node_limit && row[7] >= 0)
            root = row[2];
        if (root < -2""",
)
replace(
    """                (row[1] == PEER_FORMAL && (!(flags & PEER_S_PARAMETER) ||
                                         cell64(sym, 56) != function))) {
                gt_peer_reject(route, 53""",
    """                (row[1] == PEER_FORMAL && (!(flags & PEER_S_PARAMETER) ||
                                         cell64(sym, 56) != function)) ||
                (row[1] == PEER_LOCAL && ((flags & PEER_S_GLOBAL) || flags != row[8] ||
                 cell64(sym, 56) != row[5] || cell64(sym, 32) != row[6] ||
                 cell64(sym, 0) != row[7]))) {
                gt_peer_reject(route, 53""",
)
args.output.write_text(source)
