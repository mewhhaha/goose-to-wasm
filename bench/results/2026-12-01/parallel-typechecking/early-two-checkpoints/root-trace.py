#!/usr/bin/env python3
"""Observe the live dependency-payload root before the first checkpoint."""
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


replace('static int native_owner_frame_fast(int64_t tag, int64_t fn, GRef c) {', r'''
static GRef root_trace_program;
static bool root_trace_active;

static void trace_payload_root(GRef c, int64_t tag, int64_t fn) {
    enum { SYMBOL_HEADS = 35, EFFECT_HEADS = 37, LINK_OWNER = 2402, VALUE_PARAMETER = 17710 };
    if (!root_trace_active || stream_stage != 0 || (tag != 1 && tag != 2) ||
        (fn != 393949 && fn != 393958 && fn != 394019 && fn != 394686)) return;
    const GRef p = root_trace_program;
    const OwnerRows heads = owner_table(p, c, SYMBOL_HEADS);
    const OwnerRows roots = owner_table(p, c, own_table[O_ROOTS]);
    const OwnerRows effect_heads = owner_table(p, c, EFFECT_HEADS);
    const OwnerRows effects = owner_table(p, c, own_table[O_EFFECTS]);
    const OwnerRows symbols = owner_table(p, c, own_table[O_SYMBOLS]);
    const uint8_t *link = owner_row(symbols, LINK_OWNER, 112);
    const uint8_t *value = owner_row(symbols, VALUE_PARAMETER, 112);
    int32_t at = LINK_OWNER + 9 < heads.len ? cell32(owner_row(heads, LINK_OWNER + 9, 4), 0) : -1;
    const int32_t root_head = at;
    size_t root_count = 0;
    bool carries_value = false, invalidates_value = false;
    while (at >= 0) {
        const uint8_t *r = owner_row(roots, at, 16);
        carries_value |= cell32(r, 4) == VALUE_PARAMETER;
        root_count++;
        int32_t next = cell32(r, 12);
        assert(next < at);
        at = next;
    }
    int64_t effect = fn < effect_heads.len ? cell64(owner_row(effect_heads, fn, 20), 0) : -1;
    for (size_t count = 0; effect >= 0; count++) {
        assert(count < (size_t)effects.len);
        const uint8_t *r = owner_row(effects, effect, 32);
        invalidates_value |= cell64(r, 8) == VALUE_PARAMETER && cell64(r, 16) == 2;
        int64_t next = cell64(r, 24);
        assert(next < 0 || (next != effect && next < effects.len));
        effect = next;
    }
    const char role = prepare_ordered_tape ? 'S' : owned_side == WORKER ? 'W' : 'P';
    fprintf(stderr, "LIVE_PAYLOAD_ROOT %c %" PRId64 " %" PRId64 " %d %zu %d %d %" PRId64
                    " %" PRId64 " %" PRIu64 "\n", role, tag, fn, root_head, root_count,
            carries_value, invalidates_value, cell64(link, 16), cell64(value, 16), delta_ns());
}

static int native_owner_frame_fast(int64_t tag, int64_t fn, GRef c) {''')
replace('''    if (!owner_direct || (owned_side < 0 && !prepare_ordered_tape)) return false;
    prepare_root_boundary(c, tag, fn, false);''','''    if (!owner_direct || (owned_side < 0 && !prepare_ordered_tape)) return false;
    trace_payload_root(c, tag, fn);
    prepare_root_boundary(c, tag, fn, false);''')
replace('''        native_owner_open(p, c);
        DeltaProgram *program''','''        native_owner_open(p, c);
        root_trace_program = p;
        root_trace_active = getenv("GOOSE_NATIVE_EARLY_ORIGIN") != NULL;
        DeltaProgram *program''')
args.output.write_text(source)
