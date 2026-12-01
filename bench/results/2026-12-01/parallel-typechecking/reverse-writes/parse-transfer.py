#!/usr/bin/env python3
"""Reuse live deferred parse results for stable bodies inside canonicalModule."""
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


replace('''G_L94060 g_t0 g_fn94060(int64_t g_base,g_t354 g_s8691,g_t1515 g_s8692,g_t5 g_s8693) {''',
        '''static bool reverse_parse_begin(GRef p, GRef c, int64_t fn);
static void reverse_parse_end(GRef p, GRef c);
G_L94060 g_t0 g_fn94060(int64_t g_base,g_t354 g_s8691,g_t1515 g_s8692,g_t5 g_s8693) {''')
replace('''g_t5 g_v29=g_s8693;
g_fn40674(g_base+0,g_v28,g_v29);
g_t1 g_v30''',
        '''g_t5 g_v29=g_s8693;
if (!g_s15957 || !reverse_parse_begin(g_v28, g_s8692, g_v29)) {
g_fn40674(g_base+0,g_v28,g_v29);
if (g_s15957) reverse_parse_end(g_v28, g_s8692);
}
g_t1 g_v30''')

replace('static int reverse_role(void) {',
        r'''enum {
    REVERSE_PARSE_RECORDS = 192, REVERSE_PARSE_NODES = 1024,
    REVERSE_PARSE_TOKENS = 4096,
    REVERSE_OPEN = 9, REVERSE_CLOSE = 10
};
#define REVERSE_DEFERRED UINT64_C(4398046511104)
typedef struct {
    uint64_t ready;
    int64_t function, body, first_node, count;
    int64_t token_first, token_count;
    LiveNode before, result, declaration;
    LiveNode rows[REVERSE_PARSE_NODES];
    uint8_t tags[REVERSE_PARSE_NODES];
    uint8_t tokens[REVERSE_PARSE_TOKENS * 32];
} ReverseParse;
static ReverseParse *reverse_parse;
static size_t reverse_parse_count;
static bool reverse_parse_scope, reverse_parse_install;

static const int reverse_parse_guard_tables[] = {
    T_P_text, T_P_tokens, T_P_sources, T_P_node_extra_slots, T_P_node_extra_direct,
    T_P_node_extras, T_P_token_columns, T_P_types, T_P_symbols, T_P_diagnostics,
    T_P_warnings, T_P_messages, T_P_ident_table,
};
#define PARSE_GUARDS (sizeof reverse_parse_guard_tables / sizeof *reverse_parse_guard_tables)
static struct {
    ReverseParse *saving;
    const ReverseParse *checking;
    int64_t start, extra_neg, ident_count;
    int64_t size[PARSE_GUARDS];
} reverse_parse_inflight;
static size_t reverse_parse_visits, reverse_parse_hits, reverse_parse_equal, reverse_parse_diff;
static size_t reverse_parse_eligible, reverse_parse_rejected;
static uint64_t reverse_parse_work;

static int reverse_role(void) {''')

replace('static void reverse_plan_specs',
        'static void reverse_plan_specs')  # Assert the prerequisite typed-row transform.
replace('''static void reverse_slice_enter(GRef p, GRef c, int64_t fn, const int64_t *lengths) {''',
        r'''static uint16_t reverse_token_source(const uint8_t *t) {
    uint16_t id;
    memcpy(&id, t + 28, sizeof id);
    return id;
}

static int64_t reverse_parse_token_count(OwnerRows tokens, int64_t first, int64_t limit) {
    if (first < 0 || first >= limit) return 0;
    int depth = 0;
    int64_t max = first + REVERSE_PARSE_TOKENS;
    if (max > limit) max = limit;
    uint16_t source = reverse_token_source(owner_row(tokens, first, 32));
    for (int64_t index = first; index < max; index++) {
        const uint8_t *token = owner_row(tokens, index, 32);
        if (reverse_token_source(token) != source) return 0;
        if (token[30] == REVERSE_OPEN) depth++;
        else if (token[30] == REVERSE_CLOSE && !--depth) return index - first + 1;
    }
    return 0;
}

static bool reverse_parse_row(const ReverseParse *packet, LiveNode *out, int64_t offset,
                              int64_t node_start, bool root) {
    int64_t start[O_COUNT], end[O_COUNT], to[O_COUNT];
    memcpy(start, owned->base, sizeof start);
    memcpy(end, start, sizeof end);
    memcpy(to, start, sizeof to);
    start[O_NODES] = packet->first_node;
    end[O_NODES] = packet->first_node + packet->count;
    to[O_NODES] = node_start;
    unsigned external = 0;
    reverse_relocation = (ReverseRelocation){owned->base, start, to, end, &external};
    *out = root ? live_move_node(packet->result, 0) :
                  live_move_node(packet->rows[offset], packet->tags[offset]);
    reverse_relocation = (ReverseRelocation){0};
    return !external;
}

static bool reverse_parse_begin(GRef p, GRef c, int64_t fn) {
    if (!reverse_parse_scope || fn < 0 || fn >= owned->base[O_NODES]) return false;
    int role = reverse_role();
    if (role < 0) return false;
    uint64_t start = delta_ns();
    SPARSE_REQUIRE(!reverse_parse_inflight.saving && !reverse_parse_inflight.checking);
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    LiveNode declaration, before;
    memcpy(&declaration, owner_row(nodes, fn, 64), 64);
    int64_t body = declaration.right;
    if (body < 0 || body >= owned->base[O_NODES]) return false;
    memcpy(&before, owner_row(nodes, body, 64), 64);
    if (!(before.flags & REVERSE_DEFERRED) || before.token < 0 ||
        before.token >= owned->base[O_TOKENS]) return false;
    OwnerRows tokens = owner_table(p, c, T_P_tokens);
    if (owner_row(tokens, before.token, 32)[30] != REVERSE_OPEN ||
        before.integer != before.token + 1) return false;

    if (role == 0) {
        if (reverse_parse_count == REVERSE_PARSE_RECORDS) return false;
        int64_t count = reverse_parse_token_count(tokens, before.token, owned->base[O_TOKENS]);
        if (!count) return false;
        ReverseParse *packet = &reverse_parse[reverse_parse_count];
        packet->function = fn;
        packet->body = body;
        packet->first_node = nodes.len;
        packet->declaration = declaration;
        packet->before = before;
        packet->token_first = before.token;
        packet->token_count = count;
        memcpy(packet->tokens, owner_row(tokens, before.token, 32), (size_t)count * 32);
        for (size_t i = 0; i < PARSE_GUARDS; i++)
            reverse_parse_inflight.size[i] = owner_table(p, c, reverse_parse_guard_tables[i]).len;
        const DeltaProgram *program = (const DeltaProgram *)g_address(p);
        reverse_parse_inflight.extra_neg = program->P_node_extra_neg;
        reverse_parse_inflight.ident_count = program->P_ident_count;
        reverse_parse_inflight.saving = packet;
        return false;
    }

    reverse_parse_visits++;
    const ReverseParse *packet = NULL;
    for (size_t i = 0; i < REVERSE_PARSE_RECORDS; i++) {
        const ReverseParse *candidate = &reverse_parse[i];
        if (!__atomic_load_n(&candidate->ready, __ATOMIC_ACQUIRE)) break;
        if (candidate->function == fn) {
            packet = candidate;
            break;
        }
    }
    if (!packet || packet->body != body ||
        memcmp(&packet->before, &before, 64) ||
        packet->declaration.first != declaration.first ||
        packet->declaration.token != declaration.token ||
        packet->token_first != before.token ||
        memcmp(packet->tokens, owner_row(tokens, before.token, 32),
               (size_t)packet->token_count * 32))
        return false;

    LiveNode moved[REVERSE_PARSE_NODES], root;
    if (!reverse_parse_row(packet, &root, 0, nodes.len, true)) return false;
    for (int64_t i = 0; i < packet->count; i++)
        if (!reverse_parse_row(packet, &moved[i], i, nodes.len, false)) return false;

    reverse_parse_hits++;
    if (!reverse_parse_install) {
        reverse_parse_inflight.checking = packet;
        reverse_parse_inflight.start = nodes.len;
        return false;
    }

    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    for (int64_t i = 0; i < packet->count; i++)
        g_push_nn(program->P_nodes, 3, -1, 0, sizeof(LiveNode), &moved[i]);
    memcpy(nodes.data + (size_t)body * sizeof root, &root, sizeof root);
    reverse_parse_work += delta_ns() - start;
    return true;
}

static void reverse_parse_end(GRef p, GRef c) {
    if (reverse_parse_inflight.saving) {
        ReverseParse *packet = reverse_parse_inflight.saving;
        reverse_parse_inflight.saving = NULL;
        const DeltaProgram *program = (const DeltaProgram *)g_address(p);
        bool accept = program->P_node_extra_neg == reverse_parse_inflight.extra_neg &&
                      program->P_ident_count == reverse_parse_inflight.ident_count;
        for (size_t i = 0; i < PARSE_GUARDS; i++)
            accept &= owner_table(p, c, reverse_parse_guard_tables[i]).len == reverse_parse_inflight.size[i];
        OwnerRows nodes = owner_table(p, c, T_P_nodes);
        OwnerRows tokens = owner_table(p, c, T_P_tokens);
        int64_t count = nodes.len - packet->first_node;
        if (!accept || count < 0 || count > REVERSE_PARSE_NODES ||
            memcmp(&packet->declaration, owner_row(nodes, packet->function, 64), 64) ||
            memcmp(packet->tokens, owner_row(tokens, packet->token_first, 32),
                   (size_t)packet->token_count * 32)) {
            reverse_parse_rejected++;
            return;
        }
        packet->count = count;
        memcpy(&packet->result, owner_row(nodes, packet->body, 64), 64);
        OwnerRows old_nodes = publish_nodes, old_types = publish_types;
        publish_nodes = nodes;
        publish_types = owner_table(p, c, T_P_types);
        for (int64_t i = 0; i < count; i++) {
            memcpy(&packet->rows[i], owner_row(nodes, packet->first_node + i, 64), 64);
            packet->tags[i] = live_node_tags(&packet->rows[i]);
        }
        publish_nodes = old_nodes;
        publish_types = old_types;
        reverse_parse_count++;
        reverse_parse_eligible++;
        __atomic_store_n(&packet->ready, delta_ns(), __ATOMIC_RELEASE);
    } else if (reverse_parse_inflight.checking) {
        const ReverseParse *packet = reverse_parse_inflight.checking;
        reverse_parse_inflight.checking = NULL;
        OwnerRows nodes = owner_table(p, c, T_P_nodes);
        int64_t first = reverse_parse_inflight.start;
        bool equal = nodes.len == first + packet->count;
        if (equal) {
            LiveNode result;
            equal = reverse_parse_row(packet, &result, 0, first, true) &&
                    !memcmp(&result, owner_row(nodes, packet->body, 64), 64);
            for (int64_t i = 0; equal && i < packet->count; i++) {
                equal = reverse_parse_row(packet, &result, i, first, false) &&
                        !memcmp(&result, owner_row(nodes, first + i, 64), 64);
            }
        }
        if (equal) reverse_parse_equal++;
        else reverse_parse_diff++;
    }
}

static void reverse_slice_enter(GRef p, GRef c, int64_t fn, const int64_t *lengths) {''')
replace('''    if (reverse_role() != 1) return;
    const ReverseSlice''',
        '''    if (reverse_parse && reverse_role() >= 0)
        reverse_parse_scope = true;
    if (reverse_role() != 1) return;
    const ReverseSlice''')
replace('''    if (role < 0) return;
    if (role == 1)
        reverse_verify_specs''',
        r'''    if (role < 0) return;
    if (reverse_parse) {
        reverse_parse_scope = false;
        fprintf(stderr, "LIVE_REVERSE_PARSE %d %d %zu %zu %zu %zu %zu %zu %" PRIu64 "\n",
                role, reverse_parse_install, reverse_parse_eligible, reverse_parse_rejected,
                reverse_parse_visits, reverse_parse_hits, reverse_parse_equal,
                reverse_parse_diff, reverse_parse_work);
    }
    if (role == 1)
        reverse_verify_specs''')
replace('''    reverse_slice_enabled = getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS") != NULL;''',
        '''    const char *parse = getenv("GOOSE_NATIVE_REVERSE_PARSE");
    if (parse) {
        SPARSE_REQUIRE(!strcmp(parse, "install") || !strcmp(parse, "shadow"));
        reverse_parse_install = !strcmp(parse, "install");
        reverse_parse = stream_mapping(REVERSE_PARSE_RECORDS * sizeof *reverse_parse);
    }
    reverse_slice_enabled = parse || getenv("GOOSE_NATIVE_REVERSE_TYPED_ROWS") != NULL;''')
args.output.write_text(source)
