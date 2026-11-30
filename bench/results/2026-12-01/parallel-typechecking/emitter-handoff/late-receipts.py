#!/usr/bin/env python3
"""Try the typed effect summary on two more high-duplication declarations."""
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


replace(
    """    PEER_EMITTER = 812117,""",
    """    PEER_EMITTER = 812117, PEER_BUILD_ANALYSIS = 662868, PEER_WIRE_ANALYSIS = 110362,""",
)
replace(
    """    return function == PEER_EMITTER && build_peer_mode && getenv("GOOSE_NATIVE_EMITTER_PEER");""",
    """    if (!build_peer_mode || !getenv("GOOSE_NATIVE_EMITTER_PEER")) return 0;
    if (function == PEER_EMITTER) return 1;
    return (function == PEER_BUILD_ANALYSIS || function == PEER_WIRE_ANALYSIS) &&
           getenv("GOOSE_NATIVE_LATE_RECEIPTS");""",
)
replace(
    """    return cell64(r, 0) == 9 && cell64(r, 24) >= 0 &&
           cell64(r, 24) < peer_exchange->node_limit ? result : -1;""",
    """    const int64_t kind = cell64(r, 0), declaration = cell64(r, 24);
    return kind == 1 || (kind == 9 && declaration >= 0 &&
                         declaration < peer_exchange->node_limit) ? result : -1;""",
)
replace(
    """        if (value_type < 0 || value_type >= peer_exchange->type_limit) return 41;""",
    """        if (value_type < 0 || value_type >= peer_exchange->type_limit) {
            fprintf(stderr, "LIVE_SUMMARY_TYPE producer %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 "\\n", function, root, value_type,
                    peer_exchange->type_limit);
            return 41;
        }""",
)
replace(
    """    if (packet[2] != cell32(node, 20) || packet[3] != type || result < 0 || packet[5] != result ||""",
    """    const bool infer_void = function == PEER_WIRE_ANALYSIS && result < 0 &&
        type >= 0 && type < view.types.len && type < peer_exchange->type_limit &&
        cell64(owner_row(view.types, type, 173), 8) < 0 && packet[5] == 0;
    if (packet[2] != cell32(node, 20) || packet[3] != type ||
        (!infer_void && (result < 0 || packet[5] != result)) ||""",
)
replace(
    """    checker->C_function_node = caller;
    OwnerRows nodes = owner_table(p, c, T_P_nodes);""",
    """    checker->C_function_node = caller;
    if (infer_void) {
        live_set_word((uint8_t *)owner_row(view.types, type, 173), 8, 0);
        g_fn16271(base + 2, p, type);
    }
    OwnerRows nodes = owner_table(p, c, T_P_nodes);""",
)
args.output.write_text(source)
