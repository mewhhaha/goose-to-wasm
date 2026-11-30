#!/usr/bin/env python3
"""Carry ordered return roots for the one inherited specialization."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--narrow-packet", action="store_true")
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    """G_L143868 g_t1 g_fn143868(int64_t g_base,g_t354 g_s9510,g_t1515 g_s9511,g_t5 g_s9512) {""",
    """static int receipt_return_roots(void);
G_L143868 g_t1 g_fn143868(int64_t g_base,g_t354 g_s9510,g_t1515 g_s9511,g_t5 g_s9512) {""",
)
replace(
    """if(g_v6) {
g_t5 g_v82=g_s9512;""",
    """if(g_v6 && !receipt_return_roots()) {
g_t5 g_v82=g_s9512;""",
)
replace(
    """static int checking_inherited_shape;""",
    """static int checking_inherited_shape;
static int receipt_return_roots(void) {
    return checking_inherited_shape && getenv("GOOSE_NATIVE_RETURN_ROOT_RECEIPT") != NULL;
}""",
)
replace(
    """    PEER_EMITTER_HEADER = 8, PEER_EFFECT_HEADER = 8,""",
    """    PEER_EMITTER_HEADER = 9, PEER_EFFECT_HEADER = 8, PEER_RETURN_WORDS = 5,
    PEER_SENTINEL = 3,""",
)
replace(
    """    g_reserve(packet, 3, -1, 0, sizeof *words, (int64_t)used);""",
    """    if (function == INHERITED_TARGET && getenv("GOOSE_NATIVE_RETURN_ROOT_RECEIPT")) {
        const OwnerRows links = owner_table(p, c, T_C_return_root_lists);
        const OwnerRows rows = owner_table(p, c, T_C_return_roots);
        int64_t next = function < links.len ? cell64(owner_row(links, function, 20), 0) : -1;
        while (next >= 0) {
            if (next >= rows.len || PEER_MAX - used < PEER_RETURN_WORDS) return 52;
            const uint8_t *row = owner_row(rows, next, 40);
            const int64_t root = cell64(row, 16), index = cell64(row, 8), kind = cell64(row, 24);
            if (cell64(row, 0) != function || index < 0 || kind < 0 || kind > 7) return 52;
            int64_t wire[PEER_RETURN_WORDS] = {index, PEER_SENTINEL, root, -1, kind};
            if (root >= 0) {
                if (root >= view.symbols.len) return 52;
                const uint8_t *sym = owner_row(view.symbols, root, 112);
                wire[3] = cell64(sym, 8);
                const int64_t flags = cell64(sym, 40), owner = cell64(sym, 56);
                if (wire[3] < 0 || wire[3] >= receipt_type_limit) return 52;
                if ((flags & PEER_S_GLOBAL) && root < receipt_symbol_limit)
                    wire[1] = PEER_GLOBAL;
                else if (owner == function && (flags & PEER_S_PARAMETER)) {
                    wire[1] = PEER_FORMAL;
                    wire[2] = cell64(sym, 32);
                } else {
                    fprintf(stderr, "LIVE_INHERITED_ROOT_REJECT %" PRId64 " %" PRId64
                            " %" PRId64 " %" PRId64 "\\n", root, owner, flags, kind);
                    return 52;
                }
            } else if (root < -2) return 52;
            memcpy(words + used, wire, sizeof wire);
            used += PEER_RETURN_WORDS;
            words[8]++;
            const int64_t after = cell64(row, 32);
            if (after >= 0 && after <= next) return 52;
            next = after;
        }
    }
    g_reserve(packet, 3, -1, 0, sizeof *words, (int64_t)used);""",
)
replace(
    """    if (at != used) {
        gt_peer_reject(route, 48, at, used);
        return 0;
    }

    DeltaChecker *checker""",
    """    const int64_t root_count = packet[8];
    if (root_count < 0 || root_count > (used - at) / PEER_RETURN_WORDS ||
        used - at != root_count * PEER_RETURN_WORDS ||
        (root_count && (function != INHERITED_TARGET ||
                       !getenv("GOOSE_NATIVE_RETURN_ROOT_RECEIPT")))) {
        gt_peer_reject(route, 52, root_count, used - at);
        return 0;
    }
    g_t163 returned[PEER_MAX / PEER_RETURN_WORDS];
    const OwnerRows return_links = owner_table(p, c, T_C_return_root_lists);
    const OwnerRows return_rows = owner_table(p, c, T_C_return_roots);
    int64_t prior = function < return_links.len ?
                    cell64(owner_row(return_links, function, 20), 0) : -1;
    int64_t reusable = 0;
    for (int64_t i = 0; i < root_count; ++i) {
        const int64_t *row = packet + at + i * PEER_RETURN_WORDS;
        int64_t root = -3;
        if (row[1] == PEER_SENTINEL && row[2] >= -2 && row[2] < 0 && row[3] == -1)
            root = row[2];
        else if (row[1] == PEER_GLOBAL && row[2] >= 0 && row[2] < receipt_symbol_limit)
            root = row[2];
        else if (row[1] == PEER_FORMAL && row[2] >= 0 && row[2] < param_count)
            root = parameters[row[2]];
        if (root < -2 || root >= view.symbols.len || row[0] < 0 || row[4] < 0 || row[4] > 7) {
            gt_peer_reject(route, 53, row[1], row[2]);
            return 0;
        }
        if (root >= 0) {
            const uint8_t *sym = owner_row(view.symbols, root, 112);
            const int64_t flags = cell64(sym, 40);
            if (cell64(sym, 8) != row[3] ||
                (row[1] == PEER_GLOBAL && !(flags & PEER_S_GLOBAL)) ||
                (row[1] == PEER_FORMAL && (!(flags & PEER_S_PARAMETER) ||
                                         cell64(sym, 56) != function))) {
                gt_peer_reject(route, 53, root, row[3]);
                return 0;
            }
        }
        returned[i] = (g_t163){function, row[0], root, row[4], -1};
        if (prior >= 0) {
            if (prior >= return_rows.len) {
                gt_peer_reject(route, 54, prior, return_rows.len);
                return 0;
            }
            const uint8_t *existing = owner_row(return_rows, prior, 40);
            if (memcmp(existing, &returned[i], 32)) {
                gt_peer_reject(route, 54, prior, i);
                return 0;
            }
            int64_t after = cell64(existing, 32);
            if (after >= 0 && after <= prior) {
                gt_peer_reject(route, 54, prior, after);
                return 0;
            }
            prior = after;
            ++reusable;
        }
    }
    if (prior >= 0) {
        gt_peer_reject(route, 54, prior, root_count);
        return 0;
    }

    DeltaChecker *checker""",
)
replace(
    """    checker->C_function_node = caller;
    if (infer_void) {""",
    """    checker->C_function_node = caller;
    for (int64_t i = reusable; i < root_count; ++i)
        g_fn103193(base + 2, c, returned[i]);
    if (root_count)
        fprintf(stderr, "LIVE_INHERITED_ROOTS %" PRId64 " %" PRId64 "\\n", root_count, reusable);
    if (infer_void) {""",
)
replace(
    """    int64_t effect = function < lists.len ? cell64(owner_row(lists, function, 20), 0) : -1;
    while (effect >= 0) {
        if (effect >= effects.len || PEER_MAX - used < PEER_EFFECT_HEADER) return 41;""",
    """    const uint8_t *list = function < lists.len ? owner_row(lists, function, 20) : NULL;
    int64_t effect = list ? cell64(list, 0) : -1;
    const int64_t effect_count = list ? cell32(list, 16) : 0;
    while (effect >= 0) {
        if (effect >= effects.len || PEER_MAX - used < PEER_EFFECT_HEADER || words[7] >= effect_count) {
            fprintf(stderr, "LIVE_SUMMARY_EFFECT_LIMIT %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %zu\\n", function, effect, effects.len, effect_count, used);
            return 41;
        }""",
)
replace(
    """        if (root < 0 || root >= view.symbols.len || kind < 0 || kind > 7) return 41;""",
    """        if (root < 0 || root >= view.symbols.len || kind < 0 || kind > 7 ||
            cell64(e, 0) != function) {
            fprintf(stderr, "LIVE_SUMMARY_EFFECT_ROOT %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 "\\n", function, effect, cell64(e, 0), root, kind);
            return 41;
        }""",
)
replace(
    """        if (next >= 0 && next <= effect) return 41;
        effect = next;
    }""",
    """        if (next >= 0 && next <= effect && function == INHERITED_TARGET)
            fprintf(stderr, "LIVE_SUMMARY_EFFECT_ORDER %" PRId64 " %" PRId64 "\\n", effect, next);
        effect = next;
    }
    if (words[7] != effect_count) return 41;""",
)
if not args.narrow_packet:
    replace(
        "enum { PEER_MAX = 4096, PEER_SLOTS = 128,",
        "enum { PEER_MAX = 8192, PEER_SLOTS = 128,",
    )
args.output.write_text(source)
