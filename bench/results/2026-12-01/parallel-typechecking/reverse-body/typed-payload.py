#!/usr/bin/env python3
"""Measure a live reverse transfer of canonicalModule's appended checker rows."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('static OwnedTape *prepare_ordered_tape;',
        '''static OwnedTape *prepare_ordered_tape;
static void reverse_slice_enter(GRef p, GRef c, int64_t fn, const int64_t *lengths);
static void reverse_slice_leave(int64_t fn, const OwnedEvent *event);
static bool reverse_slice_enabled;''')
replace('''        out->stack[out->depth++] = idx;
        if (owned_side''',
        '''        out->stack[out->depth++] = idx;
        if (reverse_slice_enabled && tag == 1 && fn == 441229 && stream_stage == 1 && owned_side == WORKER)
            reverse_slice_enter(checkpoint_program, checkpoint_checker, fn, lengths);
        if (owned_side''')
replace('''        if (event->start_ns) event->end_ns = delta_ns();
        if (owned_side''',
        '''        if (event->start_ns) event->end_ns = delta_ns();
        if (reverse_slice_enabled && tag == 2 && fn == 441229 && stream_stage == 1 && owned_side == WORKER)
            reverse_slice_leave(fn, event);
        if (owned_side''')
replace('static int64_t live_node_id(int domain, int64_t id) {',
        r'''typedef struct {
    const int64_t *base, *from, *to, *end;
    unsigned *external;
} ReverseRelocation;
static ReverseRelocation reverse_relocation;

static int64_t live_node_id(int domain, int64_t id) {
    if (reverse_relocation.external) {
        const ReverseRelocation *m = &reverse_relocation;
        if (id >= m->from[domain] && id < m->end[domain])
            return m->to[domain] + (id - m->from[domain]);
        if (id >= m->base[domain])
            (*m->external)++;
        return id;
    }''')
replace('static void stream_prepare(GRef p) {',
        r'''/* The complete worker's entry hook only reads a released packet. The
   ordinary checker still executes and supplies the oracle for this probe. */
static const struct ReverseTable {
    int domain, table;
    size_t width;
    const char *name;
} reverse_tables[] = {
    { O_NODES, T_P_nodes, 64, "nodes" },
    { O_TYPES, T_P_types, 173, "types" },
    { O_SYMBOLS, T_P_symbols, 112, "symbols" },
    { O_SPECS, T_C_specializations, 56, "specializations" },
    { O_BINDINGS, T_C_bindings, 25, "bindings" },
    { O_ROOTS, T_C_roots, 16, "roots" },
    { O_EFFECTS, T_C_effects, 32, "effects" },
    { O_RETURNS, T_C_return_roots, 40, "returns" },
};
#define REVERSE_TABLES (sizeof reverse_tables / sizeof *reverse_tables)
#define REVERSE_BYTES (2 * 1024 * 1024)
typedef struct {
    uint64_t ready;
    int64_t begin[O_COUNT], end[O_COUNT], base[O_COUNT];
    size_t at[REVERSE_TABLES], tag_at, used;
    int32_t type;
    uint8_t bytes[REVERSE_BYTES];
} ReverseSlice;
static ReverseSlice *reverse_slices;
#define REVERSE_SPEC_CAP 256
typedef struct {
    int64_t first, count;
    uint8_t rows[REVERSE_SPEC_CAP][56];
} ReverseSpecs;
static ReverseSpecs reverse_specs;

/* Reconstruct the receiver's links from its live bucket heads and owner
   tails at entry. Capture only the new rows; inherited index writes are
   outside this probe. */
static void reverse_plan_specs(GRef p, GRef c, const ReverseSlice *s, const int64_t *at) {
    const size_t table = 3;
    SPARSE_REQUIRE(reverse_tables[table].domain == O_SPECS);
    OwnerRows hash = owner_table(p, c, T_C_spec_hash_table);
    OwnerRows owners = owner_table(p, c, T_C_specialization_rows);
    int64_t first = at[O_SPECS];
    int64_t count = s->end[O_SPECS] - s->begin[O_SPECS];
    if (count < 1 || count > REVERSE_SPEC_CAP || hash.len <= 2 * (first + count))
        return;

    int64_t common[O_COUNT];
    for (size_t d = 0; d < O_COUNT; d++)
        common[d] = s->base[d] < owned->base[d] ? s->base[d] : owned->base[d];

    uint64_t buckets[REVERSE_SPEC_CAP];
    int64_t declarations[REVERSE_SPEC_CAP];
    uint64_t mask = (uint64_t)hash.len - 1;
    unsigned external = 0;
    for (int64_t i = 0; i < count; i++) {
        uint8_t *row = reverse_specs.rows[i];
        /* Links come from the receiver's own indexes. Relocate the
           semantic prefix with those context-dependent links cleared. */
        memcpy(row, s->bytes + s->at[table] + i * sizeof reverse_specs.rows[i],
               sizeof reverse_specs.rows[i]);
        live_set_word(row, 40, -1);
        live_set_word(row, 48, -1);
        reverse_relocation = (ReverseRelocation){ common, s->begin, at, s->end, &external };
        state_relocate(T_C_specializations, row);
        reverse_relocation = (ReverseRelocation){0};
        if (external) return;
        uint64_t bucket = (uint64_t)cell64(row, 32) & mask;
        int64_t decl = cell64(row, 0);
        int64_t tail = decl < owners.len ? cell64(owner_row(owners, decl, 16), 8) : -1;
        int64_t head = cell32(owner_row(hash, bucket, 4), 0);
        for (int64_t j = i; j-- > 0;) {
            if (declarations[j] == decl) {
                tail = first + j;
                break;
            }
        }
        for (int64_t j = i; j-- > 0;) {
            if (buckets[j] == bucket) {
                head = first + j;
                break;
            }
        }
        if (tail >= first) live_set_word(reverse_specs.rows[tail - first], 40, first + i);
        live_set_word(row, 48, head);
        declarations[i] = decl;
        buckets[i] = bucket;
    }
    reverse_specs.first = first;
    reverse_specs.count = count;
}

static void reverse_verify_specs(GRef p, GRef c, const OwnedEvent *event) {
    int64_t actual = event->end[O_SPECS] - event->begin[O_SPECS];
    int64_t predicted = reverse_specs.count;
    int64_t identical = 0;
    if (event->begin[O_SPECS] == reverse_specs.first && actual == predicted) {
        OwnerRows rows = owner_table(p, c, T_C_specializations);
        for (int64_t i = 0; i < actual; i++) {
            const uint8_t *row = owner_row(rows, reverse_specs.first + i, sizeof reverse_specs.rows[i]);
            identical += !memcmp(row, reverse_specs.rows[i], sizeof reverse_specs.rows[i]);
        }
    }
    fprintf(stderr, "LIVE_REVERSE_TYPED_SPEC %" PRId64 " %" PRId64 " %" PRId64 "\n",
            predicted, actual, identical);
}

static int reverse_role(void) {
    if (stream_target == 1028544) return 0;
    if (stream_target == 1037136) return 1;
    return -1;
}

static void reverse_slice_enter(GRef p, GRef c, int64_t fn, const int64_t *lengths) {
    if (reverse_role() != 1) return;
    const ReverseSlice *sender = &reverse_slices[0];
    reverse_specs.count = 0;
    uint64_t demand = delta_ns();
    uint64_t ready = __atomic_load_n(&sender->ready, __ATOMIC_ACQUIRE);
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    int32_t type = cell32(owner_row(nodes, fn, 64), 48);
    if (ready && type == sender->type)
        reverse_plan_specs(p, c, sender, lengths);
    fprintf(stderr, "LIVE_REVERSE_TYPED_DEMAND %" PRIu64 " %" PRIu64 " %zu %d %d %" PRId64 "\n",
            demand, ready, ready ? sender->used : 0, type, ready ? sender->type : -1,
            lengths[O_NODES]);
}

static void reverse_slice_leave(int64_t fn, const OwnedEvent *event) {
    int role = reverse_role();
    if (role < 0) return;
    if (role == 1)
        reverse_verify_specs(checkpoint_program, checkpoint_checker, event);
    ReverseSlice *s = &reverse_slices[role];
    if (__atomic_load_n(&s->ready, __ATOMIC_RELAXED)) return;
    uint64_t start = delta_ns();
    memcpy(s->begin, event->begin, sizeof s->begin);
    memcpy(s->end, event->end, sizeof s->end);
    memcpy(s->base, owned->base, sizeof s->base);
    size_t used = 0;
    for (size_t t = 0; t < REVERSE_TABLES; t++) {
        const struct ReverseTable *table = &reverse_tables[t];
        int64_t first = s->begin[table->domain], last = s->end[table->domain];
        OwnerRows rows = owner_table(checkpoint_program, checkpoint_checker, table->table);
        SPARSE_REQUIRE(rows.width == table->width && first >= 0 && last <= rows.len);
        if (last < first || (uint64_t)(last - first) > (REVERSE_BYTES - used) / table->width)
            return;
        s->at[t] = used;
        size_t bytes = (size_t)(last - first) * table->width;
        if (bytes) memcpy(s->bytes + used, owner_row(rows, first, table->width), bytes);
        used += bytes;
    }
    int64_t count = s->end[O_NODES] - s->begin[O_NODES];
    s->tag_at = used;
    if ((uint64_t)count > REVERSE_BYTES - used) return;
    OwnerRows old_nodes = publish_nodes, old_types = publish_types;
    publish_nodes = owner_table(checkpoint_program, checkpoint_checker, T_P_nodes);
    publish_types = owner_table(checkpoint_program, checkpoint_checker, T_P_types);
    s->type = cell32(owner_row(publish_nodes, fn, 64), 48);
    for (int64_t i = 0; i < count; i++) {
        LiveNode node;
        memcpy(&node, s->bytes + s->at[0] + i * sizeof node, sizeof node);
        s->bytes[used++] = live_node_tags(&node);
    }
    publish_nodes = old_nodes;
    publish_types = old_types;
    s->used = used;
    uint64_t ready = delta_ns();
    __atomic_store_n(&s->ready, ready, __ATOMIC_RELEASE);
    fprintf(stderr, "LIVE_REVERSE_TYPED_SEND %d %" PRIu64 " %" PRIu64 " %zu\n",
            role, start, ready, used);
}

static void reverse_move_row(uint8_t *out, const ReverseSlice *record, size_t table_index,
                             int64_t ordinal) {
    const struct ReverseTable *table = &reverse_tables[table_index];
    memcpy(out, record->bytes + record->at[table_index] + ordinal * table->width,
           table->width);
    if (table->domain == O_NODES) {
        LiveNode node;
        memcpy(&node, out, sizeof node);
        node = live_move_node(node, record->bytes[record->tag_at + ordinal]);
        memcpy(out, &node, sizeof node);
    } else state_relocate(table->table, out);
}

static void reverse_slice_audit(void) {
    const ReverseSlice *sender = &reverse_slices[0], *receiver = &reverse_slices[1];
    if (!__atomic_load_n(&sender->ready, __ATOMIC_ACQUIRE) ||
        !__atomic_load_n(&receiver->ready, __ATOMIC_ACQUIRE)) return;
    OwnedMap saved[O_COUNT];
    memcpy(saved, native_maps, sizeof saved);
    int64_t common[O_COUNT];
    for (size_t d = 0; d < O_COUNT; d++)
        common[d] = sender->base[d] < receiver->base[d] ? sender->base[d] : receiver->base[d];

    for (size_t t = 0; t < REVERSE_TABLES; t++) {
        const struct ReverseTable *table = &reverse_tables[t];
        int d = table->domain;
        int64_t n = sender->end[d] - sender->begin[d], m = receiver->end[d] - receiver->begin[d];
        int64_t matched_ids = 0, matched_rows = 0, matched_relative = 0, external_rows = 0;
        int64_t first_bad = -1, first_matching_id_bad = -1;
        size_t bad_byte = 0;
        SPARSE_REQUIRE(table->width <= 192);
        for (int64_t i = 0; i < n && i < m; i++) {
            uint8_t a[192], b[192], relative[192];
            int64_t raw_sender = sender->begin[d] + i, raw_receiver = receiver->begin[d] + i;
            unsigned external = 0;
            reverse_relocation = (ReverseRelocation){ common, sender->begin, receiver->begin,
                                                       sender->end, &external };
            reverse_move_row(relative, sender, t, i);
            reverse_relocation = (ReverseRelocation){0};
            external_rows += external != 0;
            matched_relative += !external && !memcmp(relative, receiver->bytes +
                                       receiver->at[t] + i * table->width, table->width);

            reverse_move_row(a, sender, t, i);
            int64_t left = live_node_id(d, raw_sender);
            memcpy(native_maps, complete_map, sizeof saved);
            reverse_move_row(b, receiver, t, i);
            int64_t right = live_node_id(d, raw_receiver);
            memcpy(native_maps, saved, sizeof saved);
            matched_ids += left == right;
            bool same = !memcmp(a, b, table->width);
            matched_rows += left == right && same;
            if (first_bad < 0 && (left != right || !same)) first_bad = i;
            if (first_matching_id_bad < 0 && left == right && !same) {
                first_matching_id_bad = i;
                while (a[bad_byte] == b[bad_byte]) bad_byte++;
            }
        }
        fprintf(stderr, "LIVE_REVERSE_TYPED_AUDIT %s %" PRId64 " %" PRId64 " %" PRId64
                        " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %zu\n",
                table->name, n, m, matched_ids, matched_rows, matched_relative, external_rows,
                first_bad, first_matching_id_bad, bad_byte);
    }
}

static void stream_prepare(GRef p) {
    reverse_slice_enabled = getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS") != NULL;
    if (reverse_slice_enabled)
        reverse_slices = stream_mapping(2 * sizeof *reverse_slices);''')
replace('''                state_project();
            } else fputs''',
        '''                state_project();
                if (reverse_slice_enabled && three_checkpoints && stream_stage == 1 &&
                    target == 1028544 && complete_accepted_owners)
                    reverse_slice_audit();
            } else fputs''')
args.output.write_text(source)
