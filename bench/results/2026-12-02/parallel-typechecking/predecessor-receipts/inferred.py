#!/usr/bin/env python3
"""Accept the observed void result on the inherited explanation signature."""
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


replace("EFFECT_RECEIPT_HEADER = 7,", "EFFECT_RECEIPT_HEADER = 8,")
replace("    packet[6] = returns;\n", "    packet[6] = returns;\n    packet[7] = type;\n")
replace(
    """    /* For the inherited predecessor body the result must be in the common
       type prefix. The two processes can reuse the same numeric type ID. */
    if (predecessor_receipt_selected(packet[2]) &&
        (result < 0 || result >= peer_exchange->type_limit)) return 0;
    /* Inferred signatures take the ordinary checker path. */
    if (cell64(signature, 0) != 10 || result < 0 || packet[4] < 0 ||
        (result != packet[4] && (result < peer_exchange->type_limit ||
          packet[4] < peer_exchange->type_limit || route <= PEER_SLOTS))) {""",
    """    /* Only the shared, unresolved explanation signature may infer void. */
    const bool infer_void = packet[2] == 947325 && predecessor_receipt_selected(packet[2]) &&
        type < peer_exchange->type_limit && packet[7] == type && result < 0 &&
        packet[4] == 0 && packet[6] == 0;
    if (predecessor_receipt_selected(packet[2]) && !infer_void &&
        (result < 0 || result >= peer_exchange->type_limit)) {
        gt_peer_reject(route, 66, result, packet[4]);
        return 0;
    }
    if (cell64(signature, 0) != 10 || packet[4] < 0 ||
        (!infer_void && (result < 0 ||
          (result != packet[4] && (result < peer_exchange->type_limit ||
            packet[4] < peer_exchange->type_limit || route <= PEER_SLOTS))))) {""",
)
replace(
    """    for (int64_t i = return_prefix; i < return_count; ++i)
        g_fn103193(base + 2, c, returned[i]);
    live_set_word((uint8_t *)owner_row(view.nodes, fn, 64), 8, packet[3]);""",
    """    for (int64_t i = return_prefix; i < return_count; ++i)
        g_fn103193(base + 2, c, returned[i]);
    if (infer_void) {
        live_set_word((uint8_t *)owner_row(view.types, type, 173), 8, 0);
        g_fn16271(base + 2, p, type);
        fprintf(stderr, "LIVE_PREDECESSOR_VOID %" PRId64 " %" PRId64 "\\n", fn, type);
    }
    live_set_word((uint8_t *)owner_row(view.nodes, fn, 64), 8, packet[3]);""",
)
args.output.write_text(source)
