#!/usr/bin/env python3
"""Replay guarded scratch IDs and compare all staged core rows before bypassing."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(a, b):
    global source
    if source.count(a) != 1:
        raise ValueError(f'expected one match for {a}')
    source = source.replace(a, b)


replace('''    size_t node_count;
} BatchBodyPlan;''',
        '''    size_t node_count;
    const uint8_t *scratch;
    size_t scratch_count;
    int64_t narrowed_prefix;
} BatchBodyPlan;''')
replace('''    int64_t need_path;
    int32_t root_type''',
        '''    int64_t need_path, narrowed_count;
    int32_t root_type''')
replace('''static int64_t batch_local_fn = -1;''',
        '''static int64_t batch_local_fn = -1;
static size_t batch_scratch_slot;''')
replace('''    if (!batch_active || batch_active->source == batch_active->receiver) return false;
    if (domain == O_NODES''',
        '''    if (!batch_active) return false;
    for (size_t i = 0; i < batch_active->id_count; i++) {
        const BatchIdPair *row = &batch_active->ids[i];
        if (row->domain == domain && row->source == id) {
            *mapped = row->receiver;
            return true;
        }
    }
    if (batch_active->source == batch_active->receiver) return false;
    if (domain == O_NODES''')
replace('''    for (size_t i = 0; i < batch_active->id_count; i++) {
        const BatchIdPair *row = &batch_active->ids[i];
        if (row->domain == domain && row->source == id) {
            *mapped = row->receiver;
            return true;
        }
    }
    return false;
}

static bool batch_type_compatible''',
        '''    return false;
}

static bool batch_type_compatible''')
replace('''    replay_timing = getenv("GOOSE_NATIVE_REVERSE_TIMING") != NULL;
    const char *mode''',
        '''    replay_timing = getenv("GOOSE_NATIVE_REVERSE_TIMING") != NULL;
    reverse_node_trace = getenv("GOOSE_NATIVE_REVERSE_NODE_TRACE") != NULL;
    const char *mode''')
replace('''    pack->need_path = checker->C_need_path;''',
        '''    pack->need_path = checker->C_need_path;
    pack->narrowed_count = checker->C_narrowed_count;''')
replace('''    if (!pack || !pack->valid) return;
    OwnedTape *tape''',
        '''    if (!pack || !pack->valid) return;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    if (pack->narrowed_count != checker->C_narrowed_count) {
        pack->valid = false;
        return;
    }
    OwnedTape *tape''')
replace('''        /* In this footprint, every index-sized value in the new node
           interval is a node reference. Other values are preserved. */
        int64_t value = cell64(row, 0);
        const ReverseRelocation *map = &reverse_relocation;
        if (value >= map->from[O_NODES] && value < map->end[O_NODES])
            row_i64(row, 0, O_NODES);
        row_i64(row, 8, O_INTEGER);''',
        '''        // Scratch cells share a layout across several kinds of IDs.
        if (batch_scratch_slot < batch_active->scratch_count) {
            const uint8_t type = batch_active->scratch[batch_scratch_slot];
            if (type) row_i64(row, 0, type - 1);
        }
        row_i64(row, 8, O_INTEGER);''')
replace('''            memcpy(dst, src, (size_t)t->width);
            unsigned before = *external;''',
        '''            memcpy(dst, src, (size_t)t->width);
            batch_scratch_slot = (size_t)(j - t->sender_begin);
            unsigned before = *external;''')
replace('''    return tables && core && tape && !external && checker->C_narrowed_count == 0;''',
        '''    return tables && core && tape && !external &&
           checker->C_narrowed_count <= batch_active->narrowed_prefix;''')
replace('''        GRef ref = delta_ref(g_address(p), g_address(c), table->table);
        uint8_t *rows = replay_grow(ref, (int64_t)table->width, first + count);''',
        '''        if (!count) continue;
        GRef ref = delta_ref(g_address(p), g_address(c), table->table);
        uint8_t *rows = replay_grow(ref, (int64_t)table->width, first + count);''')
replace('''    const OwnedTape *tape = &owned->side[WORKER];
    const ReplayPacket *pack = replay_packet;
    int32_t count = tape->count - replay_staged->root - 1;''',
        r'''    cursor = replay_core_start;
    for (size_t t = 0; t < REVERSE_TABLES; t++) {
        const struct ReverseTable *table = &reverse_tables[t];
        int64_t first = event->begin[table->domain];
        int64_t end = event->end[table->domain];
        OwnerRows actual = owner_table(p, c, table->table);
        if (end != actual.len) {
            fprintf(stderr, "LIVE_BATCH_CORE_LENGTH %d %" PRId64 " %" PRId64 "\n",
                    table->table, end, actual.len);
            differences++;
        } else if (end > first &&
                   memcmp(owner_row(actual, first, table->width), replay_staged->bytes + cursor,
                          (size_t)(end - first) * table->width)) {
            size_t mismatches = 0, first_diff = 0;
            for (int64_t at = first; at < end; at++)
                if (memcmp(owner_row(actual, at, table->width), replay_staged->bytes + cursor +
                           (size_t)(at - first) * table->width, table->width)) {
                    if (!mismatches) first_diff = (size_t)at;
                    mismatches++;
                }
            fprintf(stderr, "LIVE_BATCH_CORE_MISMATCH %d %zu %zu\n", table->table,
                    mismatches, first_diff);
            differences++;
        }
        cursor += (size_t)(end - first) * table->width;
    }
    const OwnedTape *tape = &owned->side[WORKER];
    const ReplayPacket *pack = replay_packet;
    int32_t count = tape->count - replay_staged->root - 1;''')
args.output.write_text(source)
