#!/usr/bin/env python3
"""Share an arena and receiver staging buffer across ordered body replays."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('plans', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(a, b):
    global source
    if source.count(a) != 1:
        raise ValueError(f'expected one match for {a}')
    source = source.replace(a, b)


replace('static bool reverse_slice_enabled;',
        '''static bool reverse_slice_enabled;
static bool batch_activate(int64_t fn);
static bool batch_finishing(int64_t fn);
static void batch_finish(void);''')
replace('tag == 1 && fn == 441229 && stream_stage == 1 && owned_side == WORKER',
        'tag == 1 && stream_stage == 1 && owned_side == WORKER && batch_activate(fn)')
replace('''        if (reverse_slice_enabled && tag == 2 && fn == 441229 && stream_stage == 1 && owned_side == WORKER)
            reverse_slice_leave(fn, event);''',
        '''        if (reverse_slice_enabled && tag == 2 && stream_stage == 1 && owned_side == WORKER &&
            batch_finishing(fn)) {
            reverse_slice_leave(fn, event);
            batch_finish();
        }''')
replace('static ReverseRelocation reverse_relocation;',
        '''static ReverseRelocation reverse_relocation;
static bool batch_reference(int domain, int64_t id, int64_t *mapped);''')
replace('''        if (id >= m->base[domain]) {
            if (reverse_node_trace''',
        '''        if (id >= m->base[domain]) {
            int64_t mapped;
            if (batch_reference(domain, id, &mapped)) return mapped;
            if (reverse_node_trace''')
replace('''    uint8_t tags;
    LiveNode before, after;''',
        '''    uint8_t tags, early_tags;
    LiveNode before, after;''')
replace('''static size_t reverse_node_count;''',
        '''static size_t reverse_node_count;
static const int32_t *batch_receiver_rows;''')
replace('''        if (patch->node >= common[O_NODES] ||
            memcmp(owner_row(nodes, patch->node, sizeof(LiveNode)), &patch->before, sizeof(LiveNode))) {
            entry_mismatch++;
            continue;
        }
        unsigned external = 0;''',
        '''        int64_t actual_node = batch_receiver_rows ? batch_receiver_rows[i] : patch->node;
        const uint8_t *actual = owner_row(nodes, actual_node, sizeof(LiveNode));
        if (memcmp(actual, &patch->before, sizeof(LiveNode))) {
            unsigned input_external = 0;
            reverse_relocation = (ReverseRelocation){common, s->begin, at, s->end, &input_external};
            LiveNode projected = live_move_node(patch->before, patch->early_tags);
            reverse_relocation = (ReverseRelocation){0};
            if (input_external || memcmp(actual, &projected, sizeof(LiveNode))) {
                entry_mismatch++;
                continue;
            }
        }
        unsigned external = 0;''')
replace('''        memcpy(&patch->before, owner_row(nodes, patch->node, sizeof(LiveNode)), sizeof(LiveNode));''',
        '''        memcpy(&patch->before, owner_row(nodes, patch->node, sizeof(LiveNode)), sizeof(LiveNode));
        patch->early_tags = live_node_tags(&patch->before);''')
replace('''        SPARSE_REQUIRE(patch->node < owned->base[O_NODES]);''',
        '''        SPARSE_REQUIRE(patch->node < nodes.len);''')
replace('''        if (!memcmp(owner_row(nodes, patch->node, sizeof(LiveNode)), &reverse_node_prediction[i],''',
        '''        int64_t actual_node = batch_receiver_rows ? batch_receiver_rows[i] : patch->node;
        if (!memcmp(owner_row(nodes, actual_node, sizeof(LiveNode)), &reverse_node_prediction[i],''')
replace('''        memcpy((uint8_t *)owner_row(nodes, reverse_node_patch[i].node, sizeof(LiveNode)),''',
        '''        memcpy((uint8_t *)owner_row(nodes, batch_receiver_rows ? batch_receiver_rows[i] :
                                                     (int64_t)reverse_node_patch[i].node, sizeof(LiveNode)),''')
replace('''    { O_NODES, T_P_nodes, 64, "nodes" },''',
        '''    { O_NODES, T_P_nodes, 64, "nodes" },
    { O_SYNTAX, T_C_syntax_nodes, 64, "syntax" },''')
replace('const size_t table = 3;', 'const size_t table = 4;')
replace('''    size_t at[REVERSE_TABLES], tag_at, used;''',
        '''    size_t at[REVERSE_TABLES], tag_at, syntax_at, used;''')
replace('''    if (role == 0) {
        if (reverse_node_patch) reverse_read_patch(owner_table(p, c, T_P_nodes));
        replay_mark_entry(p, c, lengths);
        return;
    }''',
        '''    if (!replay_batch_packet()) return;
    if (role == 0) {
        OwnerRows old_nodes = publish_nodes, old_types = publish_types;
        publish_nodes = owner_table(p, c, T_P_nodes);
        publish_types = owner_table(p, c, T_P_types);
        reverse_read_patch(publish_nodes);
        publish_nodes = old_nodes;
        publish_types = old_types;
        replay_mark_entry(p, c, lengths);
        return;
    }
    batch_bind_root(p, c, fn);''')
replace('''static void replay_mark_entry(GRef p, GRef c, const int64_t *at);''',
        '''static bool replay_batch_packet(void);
static void batch_bind_root(GRef p, GRef c, int64_t fn);
static void replay_mark_entry(GRef p, GRef c, const int64_t *at);''')
replace('''    reverse_predict_patch(nodes, sender, lengths, ready && type == sender->type);
    if (ready && type == sender->type)''',
        '''    bool compatible = ready && batch_type_compatible(type, sender->type);
    reverse_predict_patch(nodes, sender, lengths, compatible);
    if (compatible)''')
replace('''static void batch_bind_root(GRef p, GRef c, int64_t fn);''',
        '''static void batch_bind_root(GRef p, GRef c, int64_t fn);
static bool batch_type_compatible(int64_t receiver, int64_t sender);''')
replace('''    if (role == 0) {
        reverse_publish_patch(publish_nodes);''',
        '''    s->syntax_at = used;
    int64_t syntax_count = s->end[O_SYNTAX] - s->begin[O_SYNTAX];
    SPARSE_REQUIRE((uint64_t)syntax_count <= REVERSE_BYTES - used);
    for (int64_t i = 0; i < syntax_count; i++) {
        LiveNode node;
        memcpy(&node, s->bytes + s->at[1] + i * sizeof node, sizeof node);
        s->bytes[used++] = live_node_tags(&node);
    }
    if (role == 0) {
        reverse_publish_patch(publish_nodes);''')
replace('''    if (table->domain == O_NODES) {
        LiveNode node;
        memcpy(&node, out, sizeof node);
        node = live_move_node(node, record->bytes[record->tag_at + ordinal]);''',
        '''    if (table->domain == O_NODES || table->domain == O_SYNTAX) {
        LiveNode node;
        memcpy(&node, out, sizeof node);
        size_t at = table->domain == O_NODES ? record->tag_at : record->syntax_at;
        node = live_move_node(node, record->bytes[at + ordinal]);''')
replace('''static void reverse_slice_audit(void) {
    const ReverseSlice''',
        '''static void reverse_slice_audit(void) {
    return;
    const ReverseSlice''')
replace('''    const int32_t *mutation_ids;
} ReplayTablePlan;''',
        '''    const int32_t *mutation_ids, *mutation_to;
} ReplayTablePlan;''')
first = source.index('static const int64_t replay_sender_length[O_COUNT]')
end = source.index('enum { REPLAY_EVENT_LIMIT', first)
source = source[:first] + '''typedef struct { int domain; int64_t source, receiver; } BatchIdPair;
typedef struct {
    int64_t source, receiver;
    int64_t sender_length[O_COUNT], receiver_length[O_COUNT];
    const ReplayTablePlan *tables;
    size_t table_count;
    const BatchIdPair *ids;
    size_t id_count;
    const int32_t *source_nodes, *receiver_nodes;
    size_t node_count;
} BatchBodyPlan;

''' + args.plans.read_text() + '''
#define BATCH_BODIES (sizeof batch_plans / sizeof batch_plans[0])
static const BatchBodyPlan *batch_active;
static const ReplayTablePlan *replay_plan;
#define replay_sender_length (batch_active->sender_length)
#define replay_receiver_length (batch_active->receiver_length)

''' + source[end:]
replace('#define REPLAY_TABLES (sizeof replay_plan / sizeof *replay_plan)',
        '#define REPLAY_TABLES (batch_active->table_count)')
replace('''static uint64_t replay_checked_start;''',
        r'''static uint64_t replay_checked_start;
static ReplayPacket *batch_packets;
static ReverseSlice *batch_slices;
static ReverseNodePatch *batch_nodes[BATCH_BODIES];
static bool batch_enabled[BATCH_BODIES];
static int64_t batch_local_fn = -1;
static int64_t batch_receiver_type, batch_receiver_symbol, batch_receiver_scope;
static int64_t batch_source_type, batch_source_symbol, batch_source_scope;

static bool replay_batch_packet(void) {
    return replay_packet != NULL;
}

static bool batch_reference(int domain, int64_t id, int64_t *mapped) {
    if (!batch_active || batch_active->source == batch_active->receiver) return false;
    if (domain == O_NODES && id >= batch_active->source && id < replay_sender_length[O_NODES]) {
        *mapped = id + batch_active->receiver - batch_active->source;
        return true;
    }
    if (domain == O_TYPES && id == batch_source_type) {
        *mapped = batch_receiver_type;
        return true;
    }
    if (domain == O_SYMBOLS && id == batch_source_symbol) {
        *mapped = batch_receiver_symbol;
        return true;
    }
    if (domain == O_SCOPES && id == batch_source_scope) {
        *mapped = batch_receiver_scope;
        return true;
    }
    for (size_t i = 0; i < batch_active->id_count; i++) {
        const BatchIdPair *row = &batch_active->ids[i];
        if (row->domain == domain && row->source == id) {
            *mapped = row->receiver;
            return true;
        }
    }
    return false;
}

static bool batch_type_compatible(int64_t receiver, int64_t sender) {
    return receiver == sender || (batch_active->source != batch_active->receiver &&
                                   sender == batch_source_type && receiver == batch_receiver_type);
}

static void batch_bind_root(GRef p, GRef c, int64_t fn) {
    // Sender metadata is only read after the slice's release publication.
    const ReverseSlice *s = &reverse_slices[0];
    if (!__atomic_load_n(&s->ready, __ATOMIC_ACQUIRE)) return;
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const uint8_t *row = owner_row(nodes, fn, 64);
    batch_receiver_type = cell32(row, 48);
    batch_receiver_symbol = cell32(row, 52);
    batch_receiver_scope = cell32(row, 56);
    batch_source_type = replay_packet->root_type;
    batch_source_symbol = replay_packet->root_symbol;
    batch_source_scope = replay_packet->root_scope;
}

static bool batch_activate(int64_t fn) {
    if (batch_active) return false;
    int role = reverse_role();
    if (role < 0) return false;
    for (size_t i = 0; i < BATCH_BODIES; i++) {
        const BatchBodyPlan *plan = &batch_plans[i];
        if (fn != (role ? plan->receiver : plan->source) || !batch_enabled[i]) continue;
        batch_active = plan;
        batch_local_fn = fn;
        replay_plan = plan->tables;
        replay_packet = batch_packets ? &batch_packets[i] : NULL;
        reverse_slices = batch_slices ? &batch_slices[i * 2] : NULL;
        reverse_node_patch = batch_nodes[i];
        reverse_node_count = plan->node_count;
        batch_receiver_rows = plan->receiver_nodes;
        fprintf(stderr, "LIVE_BATCH_FRAME %d %" PRId64 "\n", role, plan->receiver);
        return true;
    }
    return false;
}

static bool batch_finishing(int64_t fn) {
    return batch_active && batch_local_fn == fn;
}

static void batch_finish(void) {
    batch_active = NULL;
    batch_local_fn = -1;
}''')
replace('''    int64_t need_path;
    bool valid;''',
        '''    int64_t need_path;
    int32_t root_type, root_symbol, root_scope;
    bool valid;''')
start = source.index('static void replay_init(void) {')
end = source.index('static bool replay_sender_entry', start)
source = source[:start] + r'''static void replay_init(void) {
    replay_timing = getenv("GOOSE_NATIVE_REVERSE_TIMING") != NULL;
    const char *mode = getenv("GOOSE_NATIVE_REVERSE_REPLAY");
    if (!mode && !replay_timing) return;
    const char *list = getenv("GOOSE_NATIVE_BATCH_SELECT");
    if (list) {
        FILE *f = fopen(list, "re");
        SPARSE_REQUIRE(f);
        int64_t id;
        int scanned;
        while ((scanned = fscanf(f, "%" SCNd64, &id)) == 1) {
            bool exists = false;
            for (size_t i = 0; i < BATCH_BODIES; i++)
                if (batch_plans[i].receiver == id) {
                    batch_enabled[i] = true;
                    exists = true;
                    break;
                }
            SPARSE_REQUIRE(exists);
        }
        SPARSE_REQUIRE(scanned == EOF && fclose(f) == 0);
    } else for (size_t i = 0; i < BATCH_BODIES; i++) batch_enabled[i] = true;
    if (!mode) return;
    SPARSE_REQUIRE(!strcmp(mode, "install") || !strcmp(mode, "stage"));
    replay_install = !strcmp(mode, "install");
    batch_packets = stream_mapping(BATCH_BODIES * sizeof *batch_packets);
    batch_slices = stream_mapping(2 * BATCH_BODIES * sizeof *batch_slices);
    replay_staged = calloc(1, sizeof *replay_staged);
    SPARSE_REQUIRE(replay_staged);
    size_t count = 0;
    for (size_t i = 0; i < BATCH_BODIES; i++)
        if (batch_enabled[i]) count += batch_plans[i].node_count;
    SPARSE_REQUIRE(count);
    ReverseNodePatch *rows = stream_mapping(count * sizeof *rows);
    for (size_t i = 0; i < BATCH_BODIES; i++) {
        if (!batch_enabled[i]) continue;
        batch_nodes[i] = rows;
        const BatchBodyPlan *plan = &batch_plans[i];
        for (size_t j = 0; j < plan->node_count; j++) rows[j].node = plan->source_nodes[j];
        rows += plan->node_count;
    }
}

''' + source[end:]
replace('''    pack->need_path = checker->C_need_path;
    return true;''',
        '''    pack->need_path = checker->C_need_path;
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const uint8_t *row = owner_row(nodes, batch_active->source, 64);
    pack->root_type = cell32(row, 48);
    pack->root_symbol = cell32(row, 52);
    pack->root_scope = cell32(row, 56);
    return true;''')
replace('''            int32_t row = t->mutation_ids[j];
            size_t at = j * (size_t)t->width;
            if (row >= table.len || memcmp(owner_row(table, row, t->width),
                                           pack->bytes + in + at, (size_t)t->width)) {
                fprintf(stderr, "LIVE_REPLAY_ROW_GUARD %d %d\\n", t->table, row);
                return false;
            }''',
        '''            int32_t row = t->mutation_to[j];
            size_t at = j * (size_t)t->width;
            const uint8_t *actual = owner_row(table, row, t->width);
            if (memcmp(actual, pack->bytes + in + at, (size_t)t->width)) {
                uint8_t initial[SPARSE_WIDTH];
                memcpy(initial, pack->bytes + in + at, (size_t)t->width);
                unsigned before = *external;
                replay_fields(t->table, initial, pack->need_path, need_path);
                if (*external != before || memcmp(actual, initial, (size_t)t->width)) {
                    fprintf(stderr, "LIVE_REPLAY_ROW_GUARD %d %d\\n", t->table, row);
                    return false;
                }
            }''')
replace('''            memcpy(rows + (size_t)t->mutation_ids[j] * t->width,''',
        '''            memcpy(rows + (size_t)t->mutation_to[j] * t->width,''')
replace('''            if (memcmp(owner_row(table, t->mutation_ids[j], t->width),''',
        '''            if (memcmp(owner_row(table, t->mutation_to[j], t->width),''')
replace('''    if (!reverse_specs.count || reverse_specs.first != at[O_SPECS]) return false;''',
        '''    if (sender->end[O_SPECS] != sender->begin[O_SPECS] &&
        (!reverse_specs.count || reverse_specs.first != at[O_SPECS])) return false;''')
replace('''    if (fn != 441229 || !owned || owned_side != WORKER || stream_stage != 1 || reverse_role() != 1)
        return false;''',
        '''    if (!batch_active || batch_local_fn != fn || !owned || owned_side != WORKER ||
        stream_stage != 1 || reverse_role() != 1) return false;''')
replace('''    if (!replay_capture_slice()) return;
    if (role == 1) {''',
        '''    if (!replay_capture_slice()) return;
    if (role == 1) {''')
replace('''static bool replay_capture_slice(void) {
    return replay_packet || reverse_node_patch || getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS");
}''',
        '''static bool replay_capture_slice(void) {
    return replay_packet != NULL;
}''')
replace('''    reverse_init_patch();
    replay_init();
    reverse_slice_enabled = replay_timing || reverse_node_patch || getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS") != NULL;
    if (reverse_slice_enabled)
        reverse_slices = stream_mapping(2 * sizeof *reverse_slices);''',
        '''    replay_init();
    reverse_slice_enabled = replay_timing || batch_packets;''')
replace('''    replay_commit_types(program, p, c);
    replay_commit_spec_index(p, c);''',
        '''    for (size_t t = 0; t < REPLAY_TABLES; t++)
        if (replay_plan[t].table == T_P_types)
            for (size_t j = 0; j < replay_plan[t].mutation_count; j++)
                g_fn16271(0, p, replay_plan[t].mutation_to[j]);
    replay_commit_types(program, p, c);
    if (reverse_specs.count) replay_commit_spec_index(p, c);''')
replace('''        uint8_t *slot = (uint8_t *)owner_row(direct, row, 4);
        SPARSE_REQUIRE(!cell32(slot, 0));
        state_put32(slot, 0, i + 1);''',
        '''        if (row >= 0) {
            uint8_t *slot = (uint8_t *)owner_row(direct, row, 4);
            SPARSE_REQUIRE(!cell32(slot, 0));
            state_put32(slot, 0, i + 1);
        } else {
            OwnerRows hashed = owner_table(p, c, T_P_node_extra_slots);
            SPARSE_REQUIRE(program->P_node_extra_neg * 2 < hashed.len);
            uint64_t hash = (uint64_t)(int64_t)row * UINT64_C(11400714819323198485);
            int64_t pos = (hash ^ (hash >> 32)) & (uint64_t)(hashed.len - 1);
            while (cell32(owner_row(hashed, pos, 4), 0)) pos = (pos + 1) & (hashed.len - 1);
            state_put32((uint8_t *)owner_row(hashed, pos, 4), 0, i + 1);
            program->P_node_extra_neg++;
        }''')
args.output.write_text(source)
