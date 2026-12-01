#!/usr/bin/env python3
"""Trace the owners on both sides of the first early checkpoint mismatch."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('static void checkpoint_show_shape(', r'''
static bool trace_early_origin(void) {
    return stream_stage == 0 && getenv("GOOSE_NATIVE_EARLY_ORIGIN");
}

static void print_early_key(const OwnerKey *key) {
    if (key) for (int i = 0; i < key->count; i++) fprintf(stderr, " %" PRId64, key->word[i]);
    fputc('\n', stderr);
}

static void print_early_origin(char side, int32_t at, const OwnedTape *t, const OwnedMap *map) {
    const OwnedEvent *e = &t->events[at];
    int64_t lo = e->begin[O_NODES], hi = e->end[O_NODES];
    int64_t unmatched = 0;
    if (map && lo >= map->first && hi <= map->wlen)
        for (int64_t j = lo; j < hi; j++) unmatched += map->alias[j - map->first] >= map->plen;
    const OwnerKey *key = find_owner_key(t->keys, t->key_count, e->function);
    fprintf(stderr, "LIVE_EARLY_OWNER %c %d %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64,
            side, at, e->category, e->function, lo, hi, unmatched, e->begin[O_TYPES], e->end[O_TYPES],
            e->begin[O_OPERATIONS], e->end[O_OPERATIONS]);
    print_early_key(key);
}

static void trace_early_checkpoint(OwnerRows serial) {
    if (!trace_early_origin() || !prepare_ordered_tape) return;
    const OwnedMap *map = &native_maps[O_NODES];
    const OwnedTape *worker = &owned->side[WORKER], *prior = &owned->side[PREDECESSOR];
    const OwnedTape *ordered = prepare_ordered_tape;
    fprintf(stderr, "LIVE_EARLY_ORIGIN_COUNTS %d %d %d %" PRId64 " %" PRId64 " %" PRId64 "\n",
            worker->count, prior->count, ordered->count, map->first, map->plen, serial.len);
    const OwnedTape *tapes[] = {worker, prior, ordered};
    for (size_t side = 0; side < sizeof tapes / sizeof *tapes; side++) {
        const OwnedTape *tape = tapes[side];
        for (int32_t i = 0; i < tape->count; i++)
            print_early_origin("WPS"[side], i, tape, side == 0 ? map : NULL);
    }
}

static void checkpoint_show_shape(''')
replace('''    if (serial.len != live_projected_len) checkpoint_node_lengths(serial);''', '''    trace_early_checkpoint(serial);
    if (serial.len != live_projected_len) checkpoint_node_lengths(serial);''')
replace('''            begin_prepare_ordered_trace();
            look_check(base, p, c, target, check, &look_state.serial);
            finish_prepare_ordered_trace(p, c);''', '''            const bool early_origin = trace_early_origin();
            if (early_origin) {
                SPARSE_REQUIRE(!prepare_ordered_tape);
                prepare_ordered_tape = calloc(1, sizeof *prepare_ordered_tape);
                SPARSE_REQUIRE(prepare_ordered_tape);
            } else begin_prepare_ordered_trace();
            look_check(base, p, c, target, check, &look_state.serial);
            if (early_origin) {
                OwnerView view = sibling_owner_view(p, c);
                prepare_ordered_tape->key_count = owner_keys(&view, owned->base, prepare_ordered_tape->keys);
            } else finish_prepare_ordered_trace(p, c);''')
replace('''                live_verify_nodes(p, c);
                state_verify(p, c);''', '''                live_verify_nodes(p, c);
                if (early_origin) {
                    free(prepare_ordered_tape);
                    prepare_ordered_tape = NULL;
                }
                state_verify(p, c);''')
args.output.write_text(source)
