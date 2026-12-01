#!/usr/bin/env python3
"""Check whether allocation-span type aliases account for the third merge drift."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    count = source.count(needle)
    if count != 1:
        raise ValueError(f'expected one match, found {count}: {needle}')
    source = source.replace(needle, replacement)


replace('    if (complete_count)\n        compose_checkpoint_domain(&m,',
        '''    if (complete_count && (domain != O_TYPES || !getenv("GOOSE_NATIVE_TRIPLE_STRUCTURAL_TYPES")))
        compose_checkpoint_domain(&m,''')

replace('static size_t live_interned_types(', '''static size_t check_owned_type_aliases(GRef p, GRef c, bool *used, bool prune) {
    OwnedMap *map = &native_maps[O_TYPES];
    OwnerRows prior = owner_table(p, c, T_P_types);
    LiveAppends appends = live_appends(T_P_types);
    size_t removed = 0, mismatches = 0, matched = 0, unresolved = 0, pass;
    do {
        pass = 0;
        mismatches = matched = unresolved = 0;
        for (int64_t slot = map->first; slot < map->wlen; slot++) {
            int64_t ordered = map->alias[slot - map->first];
            if (ordered < 0) continue;
            uint8_t key[173];
            memcpy(key, live_append(appends, slot), sizeof key);
            if (!live_type_key(key)) {
                unresolved++;
                continue;
            }
            const uint8_t *expected = owner_row(prior, ordered, sizeof key);
            if (!memcmp(key, expected, sizeof key)) {
                matched++;
                continue;
            }
            if (mismatches < 12) {
                size_t different = 0;
                while (key[different] == expected[different]) different++;
                fprintf(stderr, "LIVE_TYPE_PAIR_DIFF %" PRId64 " %" PRId64
                        " %" PRId64 " %" PRId64 " %zu\\n",
                        slot, ordered, cell64(key, 0), cell64(expected, 0), different);
            }
            mismatches++;
            if (prune) {
                map->alias[slot - map->first] = -1;
                used[ordered - map->first] = false;
                pass++;
            }
        }
        removed += pass;
    } while (pass);
    fprintf(stderr, "LIVE_TYPE_PAIR_CHECK %zu %zu %zu %zu\\n",
            matched, mismatches, unresolved, removed);
    return removed;
}

static size_t live_interned_types(''')
replace('    size_t stored = live_interned_types(p, c, types_used);',
        '''    if (stream_target == 1028544 && getenv("GOOSE_NATIVE_TRIPLE_TYPE_AUDIT"))
        check_owned_type_aliases(p, c, types_used, complete_accepted_owners &&
                                 getenv("GOOSE_NATIVE_TRIPLE_PRUNE_TYPES"));
    size_t stored = live_interned_types(p, c, types_used);''')

replace('    if (prepare_origin_trace()) prepare_trace_prefix(p, c);',
        '''    if (prepare_origin_trace()) {
        if (complete_accepted_owners) prepare_trace_events(&complete_accepted_owners->side[WORKER], 'C');
        prepare_trace_prefix(p, c);
    }''')
replace('''        if (first < 0) first = i;
        last = i;
        rows++;
        for (int field = 0; field < LF_COUNT; ++field)''',
        '''        if (first < 0) first = i;
        last = i;
        if (rows < 8 && getenv("GOOSE_NATIVE_TRIPLE_TYPE_AUDIT"))
            fprintf(stderr, "LIVE_PREP_FIRST_NODE %" PRId64 " %d %d %d %d %d %d %d %d\\n",
                    i, cell32(a, 16), cell32(b, 16), cell32(a, 20), cell32(b, 20),
                    cell32(a, 48), cell32(b, 48), cell32(a, 52), cell32(b, 52));
        rows++;
        for (int field = 0; field < LF_COUNT; ++field)''')
args.output.write_text(source)
