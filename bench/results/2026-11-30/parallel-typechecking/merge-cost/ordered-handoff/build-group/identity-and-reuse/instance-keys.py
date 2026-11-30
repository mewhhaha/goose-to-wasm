#!/usr/bin/env python3
"""Identify equivalent nominal arguments created on each side of the fork."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('''typedef struct {
    int64_t function;
    OwnerKey key;
} BodyKey;''', '''typedef struct {
    int64_t function, specialization;
    OwnerKey key;
} BodyKey;''')
replace('''    OwnerRows nodes, types, symbols, specializations, bindings, operations;
} OwnerView;''', '''    OwnerRows nodes, types, symbols, specializations, bindings, operations;
    OwnerRows extra_lookup, extras;
} OwnerView;

static bool structural_instance_keys;''')
replace('''static void type_identity(OwnerKey *key, const OwnerView *view, const int64_t *prefix, int64_t id,''', '''static int64_t original_nominal(const OwnerView *view, int64_t declaration) {
    if (declaration < 0 || declaration >= view->extra_lookup.len) return -1;
    int32_t at = cell32(owner_row(view->extra_lookup, declaration, 4), 0);
    if (at <= 0 || at > view->extras.len) return -1;
    const uint8_t *row = owner_row(view->extras, at - 1, 32);
    return cell32(row, 0) == declaration ? cell32(row, 4) : -1;
}

static void type_identity(OwnerKey *key, const OwnerView *view, const int64_t *prefix, int64_t id,''')
replace('''        if (decl < 0 || decl >= prefix[O_NODES])
            key->valid = false;
        else
            key_add(key, decl);''', '''        if (decl >= 0 && decl < prefix[O_NODES]) {
            key_add(key, decl);
        } else if (structural_instance_keys && !operation && (kind == 8 || kind == 9)) {
            int64_t original = original_nominal(view, decl);
            int64_t argument = cell64(t, 136);
            if (original < 0 || original >= prefix[O_NODES] || argument < 0) {
                key->valid = false;
                return;
            }
            key_add(key, INT64_MIN + 1);
            key_add(key, original);
            while (argument >= 0 && key->valid) {
                const uint8_t *node = owner_row(view->nodes, argument, 64);
                type_identity(key, view, prefix, cell32(node, 48), depth + 1, false);
                argument = cell32(node, 32);
            }
            key_add(key, INT64_MIN);
        } else key->valid = false;''')
replace('static void set_body_key(BodyKey *entry, int64_t function, OwnerKey *key, size_t *size) {',
        'static void set_body_key(BodyKey *entry, int64_t function, int64_t specialization, OwnerKey *key, size_t *size) {')
replace('    entry[*size] = (BodyKey){function, *key};', '    entry[*size] = (BodyKey){function, specialization, *key};')
needle = '        set_body_key(result, function, &key, &used);'
assert source.count(needle) == 2
source = source.replace(needle, '        set_body_key(result, function, i, &key, &used);', 1)
replace(needle, '        set_body_key(result, function, -1, &key, &used);')
replace('''    owner_direct = getenv("GOOSE_NATIVE_TRACE_DIRECT") != NULL;''',
        '''    owner_direct = getenv("GOOSE_NATIVE_TRACE_DIRECT") != NULL;
    structural_instance_keys = getenv("GOOSE_NATIVE_STRUCTURAL_INSTANCE_KEYS") != NULL;''')
replace('''        owner_table(p, c, own_table[O_BINDINGS]), owner_table(p, c, own_table[O_OPERATIONS])};''',
        '''        owner_table(p, c, own_table[O_BINDINGS]), owner_table(p, c, own_table[O_OPERATIONS]),
        owner_table(p, c, 7), owner_table(p, c, own_table[O_EXTRAS])};''')
replace('''static bool map_complete[O_COUNT];''', '''// Only unique equal keys can seed an identity outside matching allocation events.
static bool instance_can_alias(const OwnedMap *map, const bool *used, int64_t work, int64_t prior) {
    if (work < map->first || work >= map->wlen || prior < map->first || prior >= map->plen) return false;
    int64_t existing = map->alias[work - map->first];
    return existing == prior || (existing < 0 && !used[prior - map->first]);
}

static bool pair_instance(const BodyKey *w, const BodyKey *p, GRef program, GRef checker,
                          bool *nodes, bool *symbols, bool *specs) {
    OwnedMap *nm = &native_maps[O_NODES], *sm = &native_maps[O_SYMBOLS], *im = &native_maps[O_SPECS];
    if (!instance_can_alias(im, specs, w->specialization, p->specialization) ||
        !instance_can_alias(nm, nodes, w->function, p->function)) return false;
    LiveAppends work = live_appends(T_C_specializations);
    OwnerRows ordered = owner_table(program, checker, T_C_specializations);
    const uint8_t *a = live_append(work, w->specialization);
    const uint8_t *b = owner_row(ordered, p->specialization, 56);
    int64_t symbol_w = cell64(a, 8), symbol_p = cell64(b, 8);
    if (cell64(a, 0) != cell64(b, 0) || cell64(a, 24) != cell64(b, 24) ||
        !instance_can_alias(sm, symbols, symbol_w, symbol_p)) return false;
    LiveAppends work_symbols = live_appends(T_P_symbols);
    OwnerRows ordered_symbols = owner_table(program, checker, T_P_symbols);
    const uint8_t *left = live_append(work_symbols, symbol_w);
    const uint8_t *right = owner_row(ordered_symbols, symbol_p, 112);
    if (cell64(left, 16) != w->function || cell64(right, 16) != p->function ||
        !known_id_equal(O_TOKENS, cell64(left, 0), cell64(right, 0)) ||
        cell64(left, 24) != -2 || cell64(right, 24) != -2 || cell64(left, 40) != cell64(right, 40))
        return false;
    bool changed = live_alias(nm, nodes, w->function, p->function);
    changed |= live_alias(sm, symbols, symbol_w, symbol_p);
    changed |= live_alias(im, specs, w->specialization, p->specialization);
    return changed;
}

static OwnedChoice *instance_choices(const OwnedTape *side, size_t *count) {
    OwnedChoice *order = calloc(side->key_count + 1, sizeof *order);
    SPARSE_REQUIRE(order);
    *count = 0;
    for (size_t i = 0; i < side->key_count; ++i) {
        if (side->keys[i].specialization >= 0)
            order[(*count)++] = (OwnedChoice){1, side->keys[i].function, &side->keys[i].key, (int32_t)i};
    }
    qsort(order, *count, sizeof *order, choice_compare);
    return order;
}

static void live_instance_aliases(GRef program, GRef checker) {
    if (!getenv("GOOSE_NATIVE_INSTANCE_ALIASES")) return;
    const OwnedTape *work = &owned->side[WORKER], *prior = &owned->side[PREDECESSOR];
    size_t wn, pn;
    OwnedChoice *w = instance_choices(work, &wn), *p = instance_choices(prior, &pn);
    bool *nodes = live_prior_usage(&native_maps[O_NODES]);
    bool *symbols = live_prior_usage(&native_maps[O_SYMBOLS]);
    bool *specs = live_prior_usage(&native_maps[O_SPECS]);
    size_t i = 0, j = 0, matched = 0, paired = 0;
    while (i < wn && j < pn) {
        int relation = choice_compare(w + i, p + j);
        if (relation < 0) { ++i; continue; }
        if (relation > 0) { ++j; continue; }
        size_t first_w = i++, first_p = j++;
        while (i < wn && !choice_compare(w + first_w, w + i)) ++i;
        while (j < pn && !choice_compare(p + first_p, p + j)) ++j;
        if (i - first_w != 1 || j - first_p != 1) continue;
        ++matched;
        paired += pair_instance(&work->keys[w[first_w].event], &prior->keys[p[first_p].event],
                                program, checker, nodes, symbols, specs);
    }
    free(specs);
    free(symbols);
    free(nodes);
    free(p);
    free(w);
    fprintf(stderr, "LIVE_INSTANCE_ALIASES %zu %zu %zu %zu\\n", wn, pn, matched, paired);
}

static bool map_complete[O_COUNT];''')
replace('''    refine_node_anchors(p, c);
    bool *types_used''', '''    refine_node_anchors(p, c);
    live_instance_aliases(p, c);
    bool *types_used''')
args.output.write_text(source)
