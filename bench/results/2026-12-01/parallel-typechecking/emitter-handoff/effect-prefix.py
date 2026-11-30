#!/usr/bin/env python3
"""Verify partial effects before replaying a completed inherited result."""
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
    """        ((packet[4] ^ cell64(node, 8)) & ~emitter_permitted) ||
        (function < lists.len && cell64(owner_row(lists, function, 20), 0) >= 0)) {
        gt_peer_reject(route, 45, result, packet[5]);""",
    """        ((packet[4] ^ cell64(node, 8)) & ~emitter_permitted) ||
        (function != INHERITED_TARGET && function < lists.len &&
         cell64(owner_row(lists, function, 20), 0) >= 0)) {
        if (function == INHERITED_TARGET)
            fprintf(stderr, "LIVE_INHERITED_SIGNATURE %" PRId64 " %" PRId64
                    " %" PRId32 " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
                    type, packet[3], cell32(node, 20), packet[2], cell64(node, 8), packet[4]);
        gt_peer_reject(route, 45, result, packet[5]);""",
)
replace(
    """    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    int64_t caller = checker->C_function_node;
    checker->C_function_node = function;
    for (int64_t i = 0; i < count; ++i)
        g_fn54486(base + 2, p, c, roots[i], kinds[i]);""",
    """    int64_t effect_prefix = 0;
    if (function == INHERITED_TARGET && function < lists.len) {
        const OwnerRows effects = owner_table(p, c, T_C_effects);
        const uint8_t *list = owner_row(lists, function, 20);
        for (int64_t at = cell64(list, 0); at >= 0; ++effect_prefix) {
            if (at >= effects.len || effect_prefix >= count) {
                gt_peer_reject(route, 55, at, effect_prefix);
                return 0;
            }
            const uint8_t *row = owner_row(effects, at, 32);
            if (cell64(row, 0) != function || cell64(row, 8) != roots[effect_prefix] ||
                cell64(row, 16) != kinds[effect_prefix]) {
                gt_peer_reject(route, 55, at, effect_prefix);
                return 0;
            }
            at = cell64(row, 24);
        }
        if (effect_prefix != cell32(list, 16)) {
            gt_peer_reject(route, 55, effect_prefix, cell32(list, 16));
            return 0;
        }
    }

    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    int64_t caller = checker->C_function_node;
    checker->C_function_node = function;
    for (int64_t i = effect_prefix; i < count; ++i)
        g_fn54486(base + 2, p, c, roots[i], kinds[i]);
    if (function == INHERITED_TARGET)
        fprintf(stderr, "LIVE_INHERITED_EFFECTS %" PRId64 " %" PRId64 "\\n",
                count, effect_prefix);""",
)
args.output.write_text(source)
