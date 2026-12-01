#!/usr/bin/env python3
"""Regenerate operation names and scope buckets in the receiving checker."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


replace("""        if (ordered_replay && replay_install && plan->receiver != 539876) continue;""",
        """        if (ordered_replay && replay_install && plan->receiver != 539876 &&
            !(plan->receiver == 524690 && getenv("GOOSE_ORDERED_REPLAY_TAGGED"))) continue;""")
replace("""static bool replay_prepare(GRef p, GRef c, const ReverseSlice *sender, const int64_t *at) {""", r"""typedef struct { int32_t bucket, head; } ReplayNameWrite;
static ReplayNameWrite *replay_name_writes;
static int32_t *replay_name_heads;
static size_t replay_name_count;

static uint8_t *replay_core_rows(const ReverseSlice *s, int domain) {
    size_t cursor = replay_core_start;
    for (size_t t = 0; t < REVERSE_TABLES; t++) {
        const struct ReverseTable *table = &reverse_tables[t];
        if (table->domain == domain) return replay_staged->bytes + cursor;
        cursor += (size_t)(s->end[table->domain] - s->begin[table->domain]) * table->width;
    }
    return NULL;
}

static uint8_t *replay_table_append(int table, int64_t *count) {
    size_t cursor = 0;
    for (size_t t = 0; t < REPLAY_TABLES; t++) {
        const ReplayTablePlan *plan = &replay_plan[t];
        cursor += replay_mutation_bytes(plan);
        if (plan->table == table) {
            *count = plan->receiver_end - plan->receiver_begin;
            return replay_staged->bytes + cursor;
        }
        if (plan->receiver_begin >= 0) cursor += replay_append_bytes(plan, false);
    }
    *count = 0;
    return NULL;
}

static bool replay_stage_operation_names(GRef p, GRef c, const ReverseSlice *s, const int64_t *at) {
    replay_name_count = 0;
    if (!ordered_replay) return true;
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    size_t token_count = (size_t)(s->end[O_TOKENS] - s->begin[O_TOKENS]);
    int64_t text_count = s->end[O_TEXT] - s->begin[O_TEXT];
    OwnerRows identifiers = owner_table(p, c, T_P_ident_table);
    if (((int64_t)token_count + program->P_ident_count) * 2 > identifiers.len)
        return false;
    uint8_t *tokens = replay_core_rows(s, O_TOKENS);
    uint8_t *new_text = replay_core_rows(s, O_TEXT);
    for (size_t i = 0; i < token_count; i++) {
        uint8_t *token = tokens + i * 32;
        int64_t start = (int64_t)cell32(token, 8) - at[O_TEXT];
        int64_t end = (int64_t)cell32(token, 12) - at[O_TEXT];
        if (token[30] != 1 || cell32(token, 16) != at[O_TOKENS] + (int64_t)i + 1 ||
            start < 0 || end > text_count || end - start < 13 ||
            memcmp(new_text + start, "__goose_", 8))
            return false;
        int64_t node = 0;
        for (int64_t j = end; j-- > end - 5;) {
            unsigned digit = new_text[j] - 'a';
            if (digit >= 26) return false;
            node = 26 * node + digit;
        }
        if (node < s->begin[O_NODES] || node >= s->end[O_NODES]) return false;
        node += at[O_NODES] - s->begin[O_NODES];
        if (node < 26 * 26 * 26 * 26) return false;
        for (int64_t j = end - 5; j < end; j++) {
            new_text[j] = (uint8_t)('a' + node % 26);
            node /= 26;
        }
        if (node) return false;
        uint32_t hash = UINT32_C(2166136261);
        for (int64_t j = start; j < end; j++)
            hash = (hash ^ new_text[j]) * UINT32_C(16777619);
        live_set_word(token, 0, hash);
    }
    int64_t count;
    const uint8_t *linked = replay_table_append(T_C_linked, &count);
    if (!count) return true;
    OwnerRows prior = owner_table(p, c, T_C_name_table);
    OwnerRows prior_linked = owner_table(p, c, T_C_linked);
    if (prior.len <= prior_linked.len + count) return false;
    int32_t *heads = realloc(replay_name_heads, (size_t)prior.len * sizeof *heads);
    if (!heads) return false;
    replay_name_heads = heads;
    ReplayNameWrite *writes = realloc(replay_name_writes, (size_t)count * sizeof *writes);
    if (!writes) return false;
    replay_name_writes = writes;
    memcpy(heads, prior.data, (size_t)prior.len * sizeof *heads);
    uint8_t *symbols = replay_core_rows(s, O_SYMBOLS);
    int64_t symbol_end = at[O_SYMBOLS] + s->end[O_SYMBOLS] - s->begin[O_SYMBOLS];
    OwnerRows prior_tokens = owner_table(p, c, T_P_tokens);
    for (int64_t i = 0; i < count; i++) {
        int32_t id = cell32(linked, (size_t)i * 4);
        if (id < at[O_SYMBOLS] || id >= symbol_end) return false;
        uint8_t *symbol = symbols + (size_t)(id - at[O_SYMBOLS]) * 112;
        int64_t token_id = cell64(symbol, 0), scope = cell64(symbol, 24);
        if (token_id < 0 || token_id >= at[O_TOKENS] + (int64_t)token_count || scope < 0)
            return false;
        const uint8_t *token = token_id < at[O_TOKENS] ?
            owner_row(prior_tokens, token_id, 32) : tokens + (size_t)(token_id - at[O_TOKENS]) * 32;
        int64_t canonical = cell32(token, 16);
        if (token[30] != 1 || canonical <= 0) return false;
        uint64_t hash = (uint64_t)-canonical * UINT64_C(11400714819323198485) ^
                        (uint64_t)scope * UINT64_C(14029467366897019727);
        int32_t bucket = (int32_t)((hash ^ (hash >> 31)) & (uint64_t)(prior.len - 1));
        live_set_word(symbol, 88, heads[bucket]);
        heads[bucket] = id;
        writes[replay_name_count++] = (ReplayNameWrite){bucket, id};
    }
    return true;
}

static void replay_commit_operation_names(GRef p, GRef c, int64_t first_token) {
    OwnerRows tokens = owner_table(p, c, T_P_tokens);
    for (int64_t id = first_token; id < tokens.len; id++) {
        const uint8_t *row = owner_row(tokens, id, 32);
        g_fn11534(0, p, id, (uint32_t)cell64(row, 0));
        SPARSE_REQUIRE(cell32(row, 16) == id + 1);
    }
    OwnerRows buckets = owner_table(p, c, T_C_name_table);
    for (size_t i = 0; i < replay_name_count; i++)
        state_put32((uint8_t *)buckets.data, replay_name_writes[i].bucket * 4,
                    replay_name_writes[i].head);
}

static bool replay_prepare(GRef p, GRef c, const ReverseSlice *sender, const int64_t *at) {""")
replace("""    bool tape = core && replay_stage_tape(sender, at, checker->C_need_path);""",
        """    bool names = core && replay_stage_operation_names(p, c, sender, at);
    if (core && !names) fputs("LIVE_REPLAY_OPERATION_NAMES_REJECT\\n", stderr);
    bool tape = names && replay_stage_tape(sender, at, checker->C_need_path);""")
replace("""    replay_commit_core(p, c, sender, at);
    replay_commit_tables(p, c);""",
        """    replay_commit_core(p, c, sender, at);
    replay_commit_tables(p, c);
    if (ordered_replay) replay_commit_operation_names(p, c, at[O_TOKENS]);""")
output.write_text(text)
