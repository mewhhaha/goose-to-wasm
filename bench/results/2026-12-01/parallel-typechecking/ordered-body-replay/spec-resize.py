#!/usr/bin/env python3
"""Stage specialization keys in receiver order, including hash-table growth."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


anchor = "static void reverse_plan_specs(GRef p, GRef c, const ReverseSlice *s, const int64_t *at) {"
if anchor not in text:
    # Some earlier transforms wrap the function signature.
    start = text.index("static void reverse_plan_specs(")
    anchor = text[start:text.index("{", start) + 1]
replace(anchor, r"""static const uint8_t *replay_slice_row(const ReverseSlice *s, int domain, int64_t source) {
    for (size_t t = 0; t < REVERSE_TABLES; t++) {
        const struct ReverseTable *table = &reverse_tables[t];
        if (table->domain == domain && source >= s->begin[domain] && source < s->end[domain])
            return s->bytes + s->at[t] + (size_t)(source - s->begin[domain]) * table->width;
    }
    return NULL;
}

static uint64_t replay_type_hash(OwnerRows prior, const ReverseSlice *s, const int64_t *at,
                                 int64_t id, unsigned depth, unsigned *errors) {
    if (id < 0) return UINT64_C(0x9e3779b97f4a7c15);
    if (depth >= 64) { ++*errors; return 0; }
    uint8_t moved[173];
    const uint8_t *row;
    if (id < at[O_TYPES]) {
        if (id >= prior.len) { ++*errors; return 0; }
        row = owner_row(prior, id, 173);
    } else {
        const uint8_t *source = replay_slice_row(s, O_TYPES, s->begin[O_TYPES] + id - at[O_TYPES]);
        if (!source) { ++*errors; return 0; }
        memcpy(moved, source, sizeof moved);
        state_relocate(T_P_types, moved);
        row = moved;
    }
    int64_t kind = cell64(row, 0);
    uint64_t h = (uint64_t)kind * UINT64_C(11400714819323198485) ^
                 (uint64_t)cell64(row, 40) * UINT64_C(14029467366897019727);
    h = (h ^ (uint64_t)cell64(row, 80) ^ ((uint64_t)cell64(row, 104) << 16) ^
         ((uint64_t)cell64(row, 112) << 24)) * UINT64_C(1099511628211);
    if (kind == 3 || kind == 4) h ^= (uint64_t)cell64(row, 16) * UINT64_C(2654435761);
    else if (kind >= 8 && kind <= 11) h ^= (uint64_t)cell64(row, 24) * UINT64_C(2654435761);
    else if (kind == 5 || kind == 6 || kind == 7) {
        h ^= (uint64_t)cell64(row, 16) ^ ((uint64_t)cell64(row, 72) << 32) ^
             ((uint64_t)cell64(row, 88) << 8);
        h = h * UINT64_C(1099511628211) ^
            replay_type_hash(prior, s, at, cell64(row, 8), depth + 1, errors);
    }
    return h ^ (h >> 29);
}

static uint64_t replay_spec_hash(GRef p, GRef c, const ReverseSlice *s, const int64_t *at,
                                const uint8_t *raw, const uint8_t *row, unsigned *errors) {
    int64_t original = cell64(row, 0), count = cell64(row, 24), start = cell64(raw, 16);
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const uint8_t *declaration = original < 0 ? NULL :
        original < nodes.len ? owner_row(nodes, original, 64) :
        replay_slice_row(s, O_NODES, cell64(raw, 0));
    if (!declaration) { ++*errors; return 0; }
    int32_t kind = cell32(declaration, 16);
    bool include_param = kind != 5 && kind != 7;
    uint64_t h = (uint64_t)original * UINT64_C(11400714819323198485) ^
                 (uint64_t)count * UINT64_C(14029467366897019727);
    OwnerRows types = owner_table(p, c, T_P_types);
    for (int64_t i = 0; i < count; i++) {
        const uint8_t *binding = replay_slice_row(s, O_BINDINGS, start + i);
        if (!binding) { ++*errors; return 0; }
        if (include_param) {
            uint64_t param = (uint64_t)live_node_id(O_NODES, cell64(binding, 0));
            h = (h ^ (param * UINT64_C(2654435761)) ^ (uint64_t)(binding[24] != 0)) *
                UINT64_C(1099511628211);
        }
        int64_t type = live_node_id(O_TYPES, cell64(binding, 8));
        h = (h ^ replay_type_hash(types, s, at, type, 0, errors)) * UINT64_C(1099511628211);
    }
    return h ^ (h >> 31);
}

""" + anchor)
replace("""    if (count < 1 || count > REVERSE_SPEC_CAP || hash.len <= 2 * (first + count))
        return;

    int64_t common[O_COUNT];""",
        """    if (count < 1 || count > REVERSE_SPEC_CAP || hash.len < 1 ||
        (!ordered_replay && hash.len <= 2 * (first + count))) return;
    int64_t cap = hash.len;
    while (cap <= 2 * (first + count)) cap *= 2;
    int32_t *grown = NULL;
    if (cap != hash.len) {
        grown = malloc((size_t)cap * sizeof *grown);
        if (!grown) return;
        memset(grown, 0xff, (size_t)cap * sizeof *grown);
        OwnerRows specs = owner_table(p, c, T_C_specializations);
        for (int64_t i = 0; i < first; i++) {
            const uint8_t *spec = owner_row(specs, i, 56);
            grown[(uint64_t)cell64(spec, 32) & (uint64_t)(cap - 1)] = (int32_t)i;
        }
    }

    int64_t common[O_COUNT];""")
replace("""    uint64_t mask = (uint64_t)hash.len - 1;
    unsigned external = 0;
    for (int64_t i = 0; i < count; i++) {""",
        """    uint64_t mask = (uint64_t)cap - 1;
    unsigned external = 0;
    for (int64_t i = 0; i < count; i++) {""")
replace("""        memcpy(row, s->bytes + s->at[table] + i * sizeof reverse_specs.rows[i],
               sizeof reverse_specs.rows[i]);""",
        """        const uint8_t *raw = s->bytes + s->at[table] + i * sizeof reverse_specs.rows[i];
        memcpy(row, raw, sizeof reverse_specs.rows[i]);""")
replace("""        state_relocate(T_C_specializations, row);
        reverse_relocation = (ReverseRelocation){0};
        if (external) return;
        uint64_t bucket =""",
        """        state_relocate(T_C_specializations, row);
        if (ordered_replay)
            live_set_word(row, 32, (int64_t)replay_spec_hash(p, c, s, at, raw, row, &external));
        reverse_relocation = (ReverseRelocation){0};
        if (external) {
            fprintf(stderr, "LIVE_REPLAY_SPEC_EXTERNAL %" PRId64 " %u\\n", i, external);
            free(grown);
            return;
        }
        uint64_t bucket =""")
replace("""        int64_t head = cell32(owner_row(hash, bucket, 4), 0);
        for (int64_t j = i; j-- > 0;) {""",
        """        int64_t head = grown ? grown[bucket] : cell32(owner_row(hash, bucket, 4), 0);
        for (int64_t j = i; j-- > 0;) {""")
replace("""    reverse_specs.first = first;
    reverse_specs.count = count;""",
        """    free(grown);
    reverse_specs.first = first;
    reverse_specs.count = count;""")
output.write_text(text)
